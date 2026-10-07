package pt.elpesclinic.messaging.api;

import java.util.List;
import java.util.Set;
import pt.elpesclinic.messaging.domain.MessagingCapability;
import pt.elpesclinic.messaging.domain.MessagingChannel;

public record ConnectionStatusResponse(List<Connection> connections) {
    public ConnectionStatusResponse {
        connections = List.copyOf(connections);
    }

    public record Connection(
            String connectionId,
            MessagingChannel channel,
            ConnectionState state,
            Set<MessagingCapability> capabilities) {
        public Connection {
            capabilities = Set.copyOf(capabilities);
        }
    }
}
