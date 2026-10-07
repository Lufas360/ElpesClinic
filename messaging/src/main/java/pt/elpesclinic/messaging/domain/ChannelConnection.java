package pt.elpesclinic.messaging.domain;

import java.util.Objects;
import java.util.Set;

public record ChannelConnection(
        String id,
        String provider,
        MessagingChannel channel,
        Set<MessagingCapability> capabilities) {

    public ChannelConnection {
        id = DomainValidation.required(id, "id");
        provider = DomainValidation.required(provider, "provider");
        channel = Objects.requireNonNull(channel, "channel must not be null");
        capabilities = Set.copyOf(
                Objects.requireNonNull(capabilities, "capabilities must not be null"));
    }
}
