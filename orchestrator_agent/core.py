from dotenv import load_dotenv
load_dotenv()

import os
import json
import re
import asyncio
import httpx
from typing import List
from pydantic import BaseModel
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage

from langfuse import get_client
from langfuse.langchain import CallbackHandler
class ExecutionPlan(BaseModel):
    agents: List[str]

langfuse = get_client()
langfuse_handler = CallbackHandler()

api_key = os.getenv("OPENAI_API_KEY")

SUMMARIZER_URL = os.getenv("SUMMARIZER_URL", "http://127.0.0.1:8101")
TRANSLATOR_URL = os.getenv("TRANSLATOR_URL", "http://127.0.0.1:8102")
ANALYZER_URL = os.getenv("ANALYZER_URL", "http://127.0.0.1:8103")

AGENTS = [
    {
        "name": "SummarizerAgent",
        "url": SUMMARIZER_URL,
        "capabilities": ["summarization"]
    },
    {
        "name": "TranslatorAgent",
        "url": TRANSLATOR_URL,
        "capabilities": ["translation"]
    },
    {
        "name": "AnalyzerAgent",
        "url": ANALYZER_URL,
        "capabilities": ["analysis"]
    },
]
llm = ChatOpenAI(
    model="gpt-4o-mini",
    temperature=0,
    api_key=api_key,
    callbacks=[langfuse_handler],
)

# ----------------------
# Planner
# ----------------------

def plan_execution(query: str):

    agent_descriptions = "\n".join(
        f"{agent['name']} → {agent['capabilities']}"
        for agent in AGENTS
    )

    planner_llm = llm.with_structured_output(ExecutionPlan)

    prompt = f"""
You are a host orchestration planner.

Available agents:
{agent_descriptions}

Choose the agents needed to complete the task.

User Query:
{query}
"""

    response = planner_llm.invoke(prompt)

    return response.agents

# ----------------------
# Agent Caller
# ----------------------

async def call_agent(base_url, text,trace_id=None):

    async with httpx.AsyncClient() as client:

        create_resp = await client.post(
            f"{base_url}/create-task",
            json={
                "input_text": str(text),
                "trace_id": trace_id
            }
        )

        create_data = create_resp.json()

        task_id = create_data.get("task_id") or create_data.get("id")

        while True:

            status_resp = await client.get(
                f"{base_url}/tasks/{task_id}"
            )

            status_data = status_resp.json()

            if status_data["status"] == "completed":
                return status_data.get("result", "")

            await asyncio.sleep(0.5)


# ----------------------
# Orchestrator
# ----------------------

async def orchestrate(query: str):

    with langfuse.trace(
        name="orchestrator_execution",
        input={"query": query}
    ) as trace:

        # -------- Planning span --------

        with trace.span(name="planning_step"):

            execution_plan = plan_execution(query)

        current_text = query

        # -------- Agent spans --------

        for agent_name in execution_plan:

            agent = next(
                (a for a in AGENTS if a["name"] == agent_name),
                None
            )

            if not agent:
                continue

            with trace.span(
                name=f"agent_execution_{agent_name}",
                input={"text": current_text}
            ):

                current_text = await call_agent(
                    agent["url"],
                    current_text,
                    trace_id=trace.id
)

        trace.update(output={"final_output": current_text})

        return execution_plan, current_text