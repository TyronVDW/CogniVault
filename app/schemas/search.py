from pydantic import BaseModel


class SearchHit(BaseModel):
    thread_id: str
    thread_title: str
    project_name: str
    snippet: str
    match_type: str  # "thread_title" | "message" | "attachment"


class SearchResponse(BaseModel):
    query: str
    hits: list[SearchHit]
    total: int
