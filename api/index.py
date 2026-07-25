from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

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


class InvokeRequest(BaseModel):
    prompt: str
    metadata: dict[str, str] | None = None


class InvokeResponse(BaseModel):
    agent_id: str
    prompt: str
    response: str
    timestamp: str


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


def _current_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


@app.post("/agents/{agent_id}/invoke", response_model=InvokeResponse)
async def invoke_agent(agent_id: str, request: InvokeRequest):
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
    registry.register(
        AgentRecord(agent_id=SENPAI_ID, department="research", capabilities=("research",), priority=100, max_load=1)
    )

    try:
        registry.get(agent_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"agent '{agent_id}' not found")

    # Simulated agent response logic.
    if agent_id == SENPAI_ID:
        reply = (
            f"Senpai Sam has processed your request: '{request.prompt}'. "
            "I recommend starting with research and then producing a concise summary."
        )
    else:
        reply = (
            f"Agent {agent_id} received the prompt '{request.prompt}'. "
            "This is a simulated response from the requested department."
        )

    return InvokeResponse(
        agent_id=agent_id,
        prompt=request.prompt,
        response=reply,
        timestamp=_current_timestamp(),
    )
