package pt.elpesclinic.messaging.inbox;

import java.util.Optional;
import pt.elpesclinic.messaging.domain.Message;

public interface InboxQueryPort {
    CursorPage<ConversationSummary> listConversations(ConversationQuery query);

    Optional<ConversationSummary> findConversation(
            InboxAccessScope scope, String conversationId);

    CursorPage<Message> listMessages(HistoryQuery query);
}
