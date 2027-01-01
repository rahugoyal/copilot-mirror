from fastapi import FastAPI

from copilot_mirror.api.routes import chat_router


def create_app() -> FastAPI:
    application = FastAPI(title="Copilot Mirror Local Bridge")
    application.include_router(chat_router)
    return application


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
