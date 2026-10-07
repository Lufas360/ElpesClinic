package pt.elpesclinic.messaging.api;

public enum ConnectionState {
    NOT_CONFIGURED,
    CONNECTING,
    CONNECTED,
    DEGRADED,
    REAUTHORIZATION_REQUIRED,
    DISCONNECTED
}
