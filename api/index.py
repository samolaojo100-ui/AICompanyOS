from fastapi import FastAPI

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
