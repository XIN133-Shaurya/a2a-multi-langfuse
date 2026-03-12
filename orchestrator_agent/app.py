from fastapi import FastAPI
from pydantic import BaseModel

from orchestrator_agent.core import orchestrate

app = FastAPI(title="Orchestrator Agent")


class ExecuteRequest(BaseModel):
    input_text: str


@app.post("/execute")
async def execute(request: ExecuteRequest):

    execution_plan, result = await orchestrate(request.input_text)

    return {
        "execution_plan": execution_plan,
        "final_output": result
    }
