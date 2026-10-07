package pt.elpesclinic.messaging.domain;

import java.util.Objects;

public record ProviderNamespace(
        String provider, MessagingChannel channel, String connectionId) {

    public ProviderNamespace {
        provider = DomainValidation.required(provider, "provider");
        channel = Objects.requireNonNull(channel, "channel must not be null");
        connectionId = DomainValidation.required(connectionId, "connectionId");
    }
}
