package pt.elpesclinic.messaging.domain;

import java.util.ArrayList;
import java.util.List;
import java.util.Objects;

public final class ChannelIdentityRegistry {
    private ChannelIdentityRegistry() {}

    public static List<ChannelIdentity> register(
            List<ChannelIdentity> existingIdentities, ChannelIdentity identity) {
        Objects.requireNonNull(existingIdentities, "existingIdentities must not be null");
        Objects.requireNonNull(identity, "identity must not be null");

        boolean duplicate = existingIdentities.stream()
                .anyMatch(existing -> existing.namespaceKey().equals(identity.namespaceKey()));
        if (duplicate) {
            throw new IllegalArgumentException(
                    "Channel identity already exists in this namespace");
        }

        var registered = new ArrayList<>(existingIdentities);
        registered.add(identity);
        return List.copyOf(registered);
    }
}
