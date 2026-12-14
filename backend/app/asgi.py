from .main import create_app
from .observability import configure_request_logging

configure_request_logging()
app = create_app()
