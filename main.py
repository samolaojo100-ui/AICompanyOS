"""
AI Company OS — bootstrap.

Startup sequence:
    1. Load configuration (.env + config/config.yaml)
    2. Run database migrations
    3. Load and validate workflow YAML files
    4. Wire up Message Bus, Task Manager, Event Log, Workflow Engine
    5. Build the LLM Gateway (Sprint 3; defaults to offline-only)
    6. Build the Memory System (Sprint 4): MemoryStore, retriever,
       summarizer, ContextBuilder
    7. Register departments with the CEO Router, passing the Gateway
       and Memory System components
    8. Register agents in the Agent Registry
    9. Register the WorkflowOrchestrator (also memory-aware) as a
       Router observer
    10. Start one task through the feature_development workflow and run
        it to completion: Founder -> CEO -> Research -> Architecture ->
        Development -> QA -> CEO -> Done.
"""

from __future__ import annotations

import logging
import sys

from app.ceo.ceo_department import CeoDepartment
from app.ceo.orchestrator import WorkflowOrchestrator
from app.ceo.router import CEORouter, RoutingError
from app.config.loader import Config
from app.database.connection import get_connection
from app.database.migrator import run_migrations, MigrationError
from app.departments.architecture import ArchitectureDepartment
from app.departments.development import DevelopmentDepartment
from app.departments.qa import QaDepartment
from app.departments.research import ResearchDepartment
from app.llm.factory import build_gateway
from app.llm.usage_ledger import LLMUsageLedger
from app.logging_setup.logging_setup import get_logger
from app.memory.context_builder import ContextBuilder
from app.memory.memory_store import MemoryStore
from app.memory.retrieval import KeywordMemoryRetriever
from app.memory.summarizer import MemorySummarizer
from app.messaging.bus import MessageBus
from app.messaging.envelope import EnvelopeValidationError
from app.registry.agent_registry import AgentRecord, AgentRegistry
from app.workflow.event_log import EventLog
from app.workflow.loader import WorkflowValidationError, load_workflows_from_dir
from app.workflow.sqlite_engine import SqliteWorkflowEngine
from app.workflow.task_manager import TaskManager


def bootstrap() -> int:
    config = Config.load()

    log_level_name = config.get("logging.level", "INFO")
    log_level = getattr(logging, str(log_level_name).upper(), logging.INFO)
    logs_dir = config.get("logging.dir", "logs")

    router_logger = get_logger("router", logs_dir=logs_dir, level=log_level)
    orchestrator_logger = get_logger("orchestrator", logs_dir=logs_dir, level=log_level)
    router_logger.info("=== AI Company OS bootstrap starting ===")

    db_path = config.get("database.path", "data/company.db")
    migrations_dir = config.get("database.migrations_dir", "app/database/migrations")
    try:
        conn = get_connection(db_path)
        applied = run_migrations(conn, migrations_dir)
        router_logger.info(
            "Database ready at %s. Migrations applied this run: %s",
            db_path,
            [m.version for m in applied] or "none (already up to date)",
        )
    except MigrationError as exc:
        router_logger.error("Migration failure: %s", exc)
        print(f"FATAL: migration failure: {exc}", file=sys.stderr)
        return 1

    workflows_dir = config.get("workflows.dir", "workflows")
    try:
        workflows = load_workflows_from_dir(workflows_dir)
        for wf in workflows.values():
            router_logger.info(
                "Loaded workflow '%s' v%s with stages: %s",
                wf.name,
                wf.version,
                [s.id for s in wf.stages],
            )
    except WorkflowValidationError as exc:
        router_logger.error("Workflow validation failure: %s", exc)
        print(f"FATAL: workflow validation failure: {exc}", file=sys.stderr)
        return 1

    message_bus = MessageBus(conn)
    task_manager = TaskManager(conn)
    event_log = EventLog(conn)
    llm_usage_ledger = LLMUsageLedger(conn)

    llm_logger = get_logger("llm_gateway", logs_dir=logs_dir, level=log_level)
    llm_gateway = build_gateway(config, llm_usage_ledger, llm_logger)

    # Sprint 4: Memory System.
    memory_store = MemoryStore(conn)
    memory_retriever = KeywordMemoryRetriever(memory_store)
    memory_summarizer = MemorySummarizer(llm_gateway=llm_gateway)
    department_instructions = {
        "research": "Focus on factual findings and cite what you considered.",
        "architecture": "Justify structural choices; note tradeoffs.",
        "development": "Describe what was implemented, not just that it was.",
        "qa": "State what was verified and what, if anything, failed.",
    }
    context_builder = ContextBuilder(memory_retriever, department_instructions)

    router = CEORouter(logger=router_logger, message_bus=message_bus)

    department_classes = {
        "ceo": CeoDepartment,
        "research": ResearchDepartment,
        "architecture": ArchitectureDepartment,
        "development": DevelopmentDepartment,
        "qa": QaDepartment,
    }
    for dept_name, dept_class in department_classes.items():
        dept_logger = get_logger(dept_name, logs_dir=logs_dir, level=log_level)
        if dept_class is CeoDepartment:
            # CEO is an orchestration endpoint, not a workflow stage — it
            # doesn't do "capability" work, so it gets no gateway or memory.
            department = dept_class(logger=dept_logger, send_callback=router.route)
        else:
            department = dept_class(
                logger=dept_logger,
                send_callback=router.route,
                llm_gateway=llm_gateway,
                context_builder=context_builder,
                memory_store=memory_store,
                summarizer=memory_summarizer,
            )
        router.register_department(department)

    router_logger.info("Registered departments: %s", router.registered_departments())

    registry = AgentRegistry()
    default_priority = int(config.get("registry.default_priority", 100))
    default_max_load = int(config.get("registry.default_max_load", 8))
    for dept_name in department_classes:
        registry.register(
            AgentRecord(
                agent_id=f"{dept_name}.default",
                department=dept_name,
                capabilities=(dept_name,),
                priority=default_priority,
                max_load=default_max_load,
            )
        )
    router_logger.info(
        "Registered agents: %s", [a.agent_id for a in registry.all_agents()]
    )

    feature_workflow = workflows["feature_development"]
    engine = SqliteWorkflowEngine(task_manager=task_manager, event_log=event_log)
    orchestrator = WorkflowOrchestrator(
        workflow=feature_workflow,
        engine=engine,
        router=router,
        task_manager=task_manager,
        event_log=event_log,
        logger=orchestrator_logger,
        memory_store=memory_store,
        memory_retriever=memory_retriever,
        summarizer=memory_summarizer,
    )
    router.add_observer(orchestrator.on_message)

    try:
        task_id = orchestrator.start_task(
            payload={"request": "Sprint 2 end-to-end pipeline smoke test"}
        )
        final_task = task_manager.get_task(task_id)
    except (EnvelopeValidationError, RoutingError) as exc:
        router_logger.error("End-to-end pipeline run failed: %s", exc)
        print(f"FATAL: end-to-end pipeline run failed: {exc}", file=sys.stderr)
        return 1

    if final_task.status != "done":
        router_logger.error(
            "Pipeline did not complete: task %s ended in status='%s', stage='%s'",
            task_id,
            final_task.status,
            final_task.current_stage,
        )
        print(
            f"FATAL: task {task_id} did not reach 'done' "
            f"(status={final_task.status}, stage={final_task.current_stage})",
            file=sys.stderr,
        )
        return 1

    events = event_log.for_task(task_id)
    llm_totals = llm_usage_ledger.totals_by_department()
    router_logger.info(
        "=== Pipeline completed successfully for task %s. Event trail: %s ===",
        task_id,
        [e.event_type.value for e in events],
    )
    print("AI Company OS — pipeline run completed successfully.")
    print(f"  Task ID: {task_id}")
    print(f"  Final status: {final_task.status}")
    print(f"  Event trail: {[e.event_type.value for e in events]}")
    print(f"  Departments registered: {router.registered_departments()}")
    print(f"  Workflows loaded: {list(workflows.keys())}")
    print(f"  LLM usage (estimated tokens by department): {llm_totals}")
    print(f"  Logs written to: {logs_dir}/")
    return 0


if __name__ == "__main__":
    sys.exit(bootstrap())
