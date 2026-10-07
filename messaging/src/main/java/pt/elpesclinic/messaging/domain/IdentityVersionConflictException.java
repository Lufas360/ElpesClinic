package pt.elpesclinic.messaging.domain;

public final class IdentityVersionConflictException extends RuntimeException {
    private final long expectedVersion;
    private final long actualVersion;

    public IdentityVersionConflictException(long expectedVersion, long actualVersion) {
        super("Channel identity version conflict");
        this.expectedVersion = expectedVersion;
        this.actualVersion = actualVersion;
    }

    public long expectedVersion() {
        return expectedVersion;
    }

    public long actualVersion() {
        return actualVersion;
    }
}
