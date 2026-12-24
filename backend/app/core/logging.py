import logging, json, sys
class JsonFormatter(logging.Formatter):
    def format(self, record):
        return json.dumps({"level": record.levelname, "logger": record.name, "message": record.getMessage()})
def configure_logging(level="INFO"):
    handler=logging.StreamHandler(sys.stdout); handler.setFormatter(JsonFormatter())
    root=logging.getLogger(); root.handlers=[handler]; root.setLevel(level)
