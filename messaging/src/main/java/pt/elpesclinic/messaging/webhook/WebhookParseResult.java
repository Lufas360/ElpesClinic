package pt.elpesclinic.messaging.webhook;

import java.util.List;
import java.util.Objects;

public record WebhookParseResult(List<WebhookMember> members, int rejectedMembers) {
    public WebhookParseResult {
        members = List.copyOf(Objects.requireNonNull(members, "members must not be null"));
        if (rejectedMembers < 0 || (members.isEmpty() && rejectedMembers == 0)) {
            throw new IllegalArgumentException("A parse result must describe at least one member");
        }
    }
}
