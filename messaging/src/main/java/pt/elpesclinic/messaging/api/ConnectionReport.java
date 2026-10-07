package pt.elpesclinic.messaging.api;

import java.util.Objects;
import pt.elpesclinic.messaging.domain.ChannelConnection;

public record ConnectionReport(ChannelConnection connection, ConnectionState state) {
    public ConnectionReport {
        connection = Objects.requireNonNull(connection, "connection must not be null");
        state = Objects.requireNonNull(state, "state must not be null");
    }
}
