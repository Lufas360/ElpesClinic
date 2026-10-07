package pt.elpesclinic.messaging.kernel;

public final class ProviderResolutionException extends RuntimeException {
    private final Reason reason;

    ProviderResolutionException(Reason reason) {
        super("Messaging provider resolution failed: " + reason.name());
        this.reason = reason;
    }

    public Reason reason() {
        return reason;
    }

    public enum Reason {
        NO_MATCH,
        MULTIPLE_MATCHES
    }
}
