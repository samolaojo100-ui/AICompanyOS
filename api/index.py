from fastapi import FastAPI
from app.registry.agent_registry import AgentRegistry, AgentRecord
from app.agents.senpai_sam import AGENT_ID as SENPAI_ID


app = FastAPI(title="AICompanyOS Sprint2")


@app.get("/")
async def root():
    return {
        "status": "ok",
        "service": "AICompanyOS sprint2",
        "agent": "senpai_sam",
    }


@app.get("/health")
async def health():
    return {"healthy": True}


def _build_registry_snapshot() -> list[dict]:
    """Create a lightweight AgentRegistry snapshot matching `main.py` defaults.

    This does not depend on running the full bootstrap; it's a read-only
    representation suitable for the status endpoint.
    """
    registry = AgentRegistry()
    default_priority = 100
    default_max_load = 8
    departments = ["ceo", "research", "architecture", "development", "qa"]
    for dept in departments:
        registry.register(
            AgentRecord(
                agent_id=f"{dept}.default",
                department=dept,
                capabilities=(dept,),
                priority=default_priority,
                max_load=default_max_load,
            )
        )
    # include senpai_sam scaffold
    registry.register(
        AgentRecord(agent_id=SENPAI_ID, department="research", capabilities=("research",), priority=100, max_load=1)
    )

    out: list[dict] = []
    for a in registry.all_agents():
        out.append(
            {
                "agent_id": a.agent_id,
                "department": a.department,
                "capabilities": list(a.capabilities),
                "priority": a.priority,
                "current_load": a.current_load,
                "max_load": a.max_load,
                "status": a.status,
                "registered_at": a.registered_at,
            }
        )
    return out


@app.get("/agents")
async def agents_list():
    """Return a snapshot list of registered agents."""
    return {"agents": _build_registry_snapshot()}


@app.get("/agents/{agent_id}")
async def agent_detail(agent_id: str):
    """Return detailed info for a single agent by `agent_id`.

    Returns 404 if not found.
    """
    registry = AgentRegistry()
    default_priority = 100
    default_max_load = 8
    departments = ["ceo", "research", "architecture", "development", "qa"]
    for dept in departments:
        registry.register(
            AgentRecord(
                agent_id=f"{dept}.default",
                department=dept,
                capabilities=(dept,),
                priority=default_priority,
                max_load=default_max_load,
            )
        )
    # include senpai_sam scaffold
    registry.register(
        AgentRecord(agent_id=SENPAI_ID, department="research", capabilities=("research",), priority=100, max_load=1)
    )

    try:
        a = registry.get(agent_id)
    except KeyError:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail=f"agent '{agent_id}' not found")

    return {
        "agent_id": a.agent_id,
        "department": a.department,
        "capabilities": list(a.capabilities),
        "priority": a.priority,
        "current_load": a.current_load,
        "max_load": a.max_load,
        "status": a.status,
        "registered_at": a.registered_at,
    }
