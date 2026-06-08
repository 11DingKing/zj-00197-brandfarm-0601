from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import engine, Base, SessionLocal
from app.routers import farms, ranking, thresholds
from app.seed_data import seed_database

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="蛋鸡场盈利能力评级系统",
    description="基于盈利和集约化双维度的蛋鸡场评级系统，支持分档阈值配置、标杆场认定、榜单筛选",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(farms.router)
app.include_router(ranking.router)
app.include_router(thresholds.router)


@app.on_event("startup")
def startup_event():
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()


@app.get("/")
def root():
    return {
        "name": "蛋鸡场盈利能力评级系统",
        "version": "2.0.0",
        "description": "全国蛋鸡场盈利能力评级与标杆筛选系统",
        "docs": "/docs",
        "endpoints": {
            "养殖场管理": "/api/farms",
            "评级榜单": "/api/ranking",
            "分档阈值与标杆管理": "/api/thresholds",
        },
    }


@app.get("/health")
def health_check():
    return {"status": "ok"}
