"""Safe failure-only taxonomy, not part of any successful source proof."""
from app.core.ifc_runtime import WORKER_FAILURE_REASONS

WORKER_REJECTIONS=frozenset({"unknown","worker_rejected","source_inventory_changed",
                            "triangle_limit","segment_limit","worker_reply_limit","memory_error"})
REASONS=WORKER_FAILURE_REASONS|WORKER_REJECTIONS|{"invalid_response"}
COORDINATOR_REASONS=WORKER_FAILURE_REASONS|{"invalid_response"}
STAGES=frozenset({"selected_geometry","portal_coordinator"})

EN={
    "unknown":"Bounded selected geometry worker could not complete extraction.",
    "wall_timeout":"The local worker reached its wall-clock deadline. Review a smaller explicitly selected scope.",
    "response_too_large":"The worker response exceeded its byte cap. Review a smaller explicitly selected scope.",
    "nonzero_exit":"The worker exited unsuccessfully; the underlying cause is not known. No verified result.",
    "signal_exit":"The worker ended by signal; the underlying cause is not known. No verified result.",
    "cpu_limit_signal":"The worker received the CPU-limit signal (SIGXCPU). Review a smaller explicitly selected scope.",
    "empty_response":"The worker completed without a response. No verified result.",
    "cancelled":"The local worker operation was cancelled. No verified result.",
    "transport_failed":"The local worker process/pipe operation failed. No verified result.",
    "worker_rejected":"The bounded worker rejected or could not interpret the supplied scope. Review original and exact explicit selection.",
    "source_inventory_changed":"Exact authored source inventory changed. Reproduce current inventory and explicitly declare selection.",
    "triangle_limit":"Selected mesh triangle cap exceeded. Review a smaller explicitly selected scope.",
    "segment_limit":"Selected projected segment cap exceeded. Review a smaller explicitly selected scope.",
    "worker_reply_limit":"Selected worker proof exceeds its reply cap. Review a smaller explicitly selected scope.",
    "memory_error":"The selected worker reported a memory allocation failure. Review a smaller explicitly selected scope.",
    "invalid_response":"Unexpected selected geometry worker output; no verified extraction proof.",
}
ES={
    "unknown":"El operador local no pudo completar la operación acotada; causa no determinada. No hay resultado verificable.",
    "wall_timeout":"El operador alcanzó su límite de tiempo. Revisa un ámbito explícito menor; no hay resultado verificable.",
    "response_too_large":"La respuesta excedió su límite de bytes. Revisa un ámbito explícito menor; no hay resultado verificable.",
    "nonzero_exit":"El proceso terminó sin éxito; no se conoce la causa subyacente. No hay resultado verificable.",
    "signal_exit":"El proceso terminó por una señal; no se conoce la causa subyacente. No hay resultado verificable.",
    "cpu_limit_signal":"El proceso recibió la señal de límite de CPU (SIGXCPU). Revisa un ámbito explícito menor.",
    "empty_response":"El proceso terminó sin respuesta. No hay resultado verificable.",
    "cancelled":"La operación local fue cancelada. No hay resultado verificable.",
    "transport_failed":"Falló el proceso o canal local. No hay resultado verificable.",
    "worker_rejected":"El operador acotado rechazó o no pudo interpretar el ámbito. Revisa el original y la selección explícita.",
    "source_inventory_changed":"Cambió el inventario exacto de la fuente. Reproduce el inventario actual y declara la selección.",
    "triangle_limit":"Se excedió el límite de triángulos. Revisa un ámbito explícito menor.",
    "segment_limit":"Se excedió el límite de segmentos. Revisa un ámbito explícito menor.",
    "worker_reply_limit":"La prueba del operador excedió su límite de respuesta. Revisa un ámbito explícito menor.",
    "memory_error":"El operador de geometría comunicó un fallo de asignación de memoria. Revisa un ámbito explícito menor.",
    "invalid_response":"La respuesta del operador no es verificable. No se ha generado un resultado válido.",
}


class SelectedOperationFailure(ValueError):
    """Public failure category with fixed wording; never arbitrary exception text."""
    def __init__(self,reason_code="unknown",stage="selected_geometry"):
        self.reason_code=reason_code if isinstance(reason_code,str) and reason_code in REASONS else "unknown"
        self.stage=stage if isinstance(stage,str) and stage in STAGES else "selected_geometry"
        if self.stage=="portal_coordinator" and self.reason_code not in COORDINATOR_REASONS:self.reason_code="unknown"
        super().__init__(f"[{self.reason_code}] {EN[self.reason_code]}")

    def public(self):
        return {"detail":ES[self.reason_code],"reason_code":self.reason_code,"stage":self.stage}


class SelectedWorkerRejection(ValueError):
    """Only explicit fixed code at a known selected worker rejection branch."""
    def __init__(self,reason_code):
        self.reason_code=reason_code if isinstance(reason_code,str) and reason_code in WORKER_REJECTIONS else "unknown"
        super().__init__(self.reason_code)
