package pt.elpesclinic.messaging.domain;

import java.util.Objects;

public record ProviderReference(ProviderNamespace namespace, Kind kind, String externalId) {
    public ProviderReference {
        namespace = Objects.requireNonNull(namespace, "namespace must not be null");
        kind = Objects.requireNonNull(kind, "kind must not be null");
        externalId = DomainValidation.required(externalId, "externalId");
    }

    public static ProviderReference participant(ProviderNamespace namespace, String externalId) {
        return new ProviderReference(namespace, Kind.PARTICIPANT, externalId);
    }

    public static ProviderReference event(ProviderNamespace namespace, String externalId) {
        return new ProviderReference(namespace, Kind.EVENT, externalId);
    }

    public static ProviderReference message(ProviderNamespace namespace, String externalId) {
        return new ProviderReference(namespace, Kind.MESSAGE, externalId);
    }

    public enum Kind {
        PARTICIPANT,
        EVENT,
        MESSAGE
    }
}
