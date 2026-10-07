package pt.elpesclinic.messaging.kernel;

import java.util.List;
import java.util.Objects;
import pt.elpesclinic.messaging.domain.ChannelConnection;
import pt.elpesclinic.messaging.port.MessagingProvider;

public final class ProviderRegistry {
    private final List<MessagingProvider> providers;

    public ProviderRegistry(List<MessagingProvider> providers) {
        this.providers = List.copyOf(Objects.requireNonNull(providers, "providers must not be null"));
    }

    MessagingProvider resolve(ChannelConnection connection) {
        var matches = providers.stream()
                .filter(provider -> provider.provider().equals(connection.provider()))
                .filter(provider -> provider.channel() == connection.channel())
                .toList();
        if (matches.isEmpty()) {
            throw new ProviderResolutionException(ProviderResolutionException.Reason.NO_MATCH);
        }
        if (matches.size() > 1) {
            throw new ProviderResolutionException(
                    ProviderResolutionException.Reason.MULTIPLE_MATCHES);
        }
        return matches.getFirst();
    }
}
