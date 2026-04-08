"""
FastAPI application created via OpenEnv's ``create_app`` factory.
"""
from openenv.core import create_app

from ..models import IncidentAction, IncidentObservation
from .environment import IncidentEnvironment

app = create_app(
    IncidentEnvironment,
    IncidentAction,
    IncidentObservation,
    env_name="incident_env",
)


def main() -> None:
    """Entry point for the incident-env server."""
    import uvicorn

    uvicorn.run(
        "incident_env.server.app:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
    )


if __name__ == "__main__":
    main()
