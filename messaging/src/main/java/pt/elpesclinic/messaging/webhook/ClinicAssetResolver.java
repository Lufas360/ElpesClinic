package pt.elpesclinic.messaging.webhook;

import java.util.Optional;
import pt.elpesclinic.messaging.domain.ChannelConnection;

@FunctionalInterface
public interface ClinicAssetResolver {
    Optional<ChannelConnection> resolve(String phoneAssetId);
}
