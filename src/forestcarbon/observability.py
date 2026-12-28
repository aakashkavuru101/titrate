"""Opt-in local OpenTelemetry without a dependency in the scientific engine."""

import hashlib
import json
import logging
from contextlib import ExitStack, contextmanager
from re import fullmatch

LOG = logging.getLogger(__name__)


def close_trace(stack):
    try:
        stack.close()
    except Exception as error:  # noqa: BLE001 - telemetry must never replace the engine outcome.
        LOG.warning("Could not finish local trace (%s)", type(error).__name__)


def manifest_hash(sources):
    records = [
        asset | {"allowed_uses": sorted(asset.get("allowed_uses", []))}
        for asset in sorted(sources, key=lambda asset: asset["asset_id"])
    ]
    payload = json.dumps(records, ensure_ascii=False, allow_nan=False, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


def code_commit(value):
    if not fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", value):
        raise ValueError("code commit must be a complete lowercase hexadecimal Git object ID")
    return value


class Trace:
    def __init__(self, tracer=None):
        self.tracer = tracer

    @contextmanager
    def span(self, name, attributes):
        if self.tracer is None:
            yield None
            return
        stack = ExitStack()
        span = trace_id = None
        try:
            span = stack.enter_context(
                self.tracer.start_as_current_span(
                    f"titrate.{name}",
                    attributes=attributes,
                    record_exception=False,
                    set_status_on_exception=False,
                )
            )
            if span is not None:
                context = span.get_span_context()
                if context.is_valid:
                    trace_id = f"{context.trace_id:032x}"
        except Exception as error:  # noqa: BLE001 - isolate optional telemetry.
            LOG.warning("Could not start local trace (%s)", type(error).__name__)
        outcome = "completed"
        try:
            yield trace_id
        except BaseException:
            outcome = "failed"
            raise
        finally:
            try:
                if span is not None:
                    span.set_attribute("titrate.outcome", outcome)
                    if outcome == "failed":
                        from opentelemetry.trace import StatusCode

                        span.set_status(StatusCode.ERROR)
            except Exception as error:  # noqa: BLE001 - isolate optional telemetry.
                LOG.warning("Could not update local trace (%s)", type(error).__name__)
            finally:
                close_trace(stack)


@contextmanager
def local_tracer(path):
    """Never use the global provider or a network exporter for the CLI trace."""
    if path is None:
        yield None
        return
    stack = ExitStack()
    try:
        try:
            from opentelemetry.sdk.resources import Resource
            from opentelemetry.sdk.trace import TracerProvider
            from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor
            from opentelemetry.sdk.trace.sampling import ALWAYS_ON

            path.parent.mkdir(parents=True, exist_ok=True)
            if path.is_symlink():
                raise OSError("local span file cannot be a symlink")
            stream = stack.enter_context(path.open("a", encoding="utf-8"))
            provider = TracerProvider(
                resource=Resource({"service.name": "titrate"}),
                sampler=ALWAYS_ON,
                shutdown_on_exit=False,
            )
            stack.callback(provider.shutdown)
            provider.add_span_processor(
                SimpleSpanProcessor(
                    ConsoleSpanExporter(
                        out=stream,
                        formatter=lambda span: span.to_json(indent=None) + "\n",
                    )
                )
            )
            tracer = provider.get_tracer("forestcarbon")
        except Exception as error:  # noqa: BLE001 - isolate optional telemetry.
            LOG.warning(
                "Local tracing unavailable (%s). Install the telemetry extra and check the workspace.",
                type(error).__name__,
            )
            tracer = None
        yield tracer
    finally:
        close_trace(stack)
