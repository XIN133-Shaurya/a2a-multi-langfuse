from langfuse import get_client
langfuse = get_client()
from fastapi import FastAPI, BackgroundTasks
from shared.schema import (
    TaskCreateRequest,
    TaskCreateResponse,
    TaskStatusResponse,
    generate_task_id
)
from shared.task_store import create_task, update_task, get_task
from summarizer_agent.graph import run_summarizer

app = FastAPI(title="Summarizer Agent")


@app.get("/agent-card")
def agent_card():
    return {
        "name": "SummarizerAgent",
        "version": "1.0",
        "capabilities": ["summarization"],
        "endpoints": {
            "create_task": "/create-task",
            "task_status": "/task/{task_id}"
        }
    }


def process_task(task_id, trace_id=None):

    update_task(task_id, status="running")
    text = get_task(task_id)["input"]

    trace = None
    if trace_id:
        trace = langfuse.trace(id=trace_id)

    if trace:
        with trace.span(name="SummarizerAgent"):
            result = run_summarizer(text)
    else:
        result = run_summarizer(text)

    update_task(task_id, status="completed", result=result)


@app.post("/create-task", response_model=TaskCreateResponse)
def create_task_endpoint(request: TaskCreateRequest, background_tasks: BackgroundTasks):
    task_id = generate_task_id()
    create_task(task_id, request.input_text)

    background_tasks.add_task(process_task, task_id, request.trace_id)

    return TaskCreateResponse(task_id=task_id, status="pending")


@app.get("/tasks/{task_id}", response_model=TaskStatusResponse)
def task_status(task_id: str):
    task = get_task(task_id)

    return TaskStatusResponse(
        task_id=task_id,
        status=task["status"],
        result=task["result"]
    )