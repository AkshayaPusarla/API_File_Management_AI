from fastapi import FastAPI
from database import Base, engine
from routes.files import router as files_router

from routes.ai import router as ai_router

from fastapi.middleware.cors import CORSMiddleware


app = FastAPI()

# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

Base.metadata.create_all(bind=engine)

app.include_router(files_router, prefix="/files", tags=["Files"])
# tags --- group related API endpoints

app.include_router(ai_router)

@app.get("/")
def home():
    return {
        "message": "File Management API is running"
    }