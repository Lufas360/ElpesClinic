package pt.elpesclinic.messaging.domain;

import java.time.Duration;
import java.time.Instant;
import java.util.Objects;
import java.util.Optional;

/**
 * Deterministic, mock-only representation of WhatsApp's free-text service-window decision.
 *
 * <p>It does not validate Meta templates, consent provenance, or a live provider response. Those
 * decisions remain production-adapter responsibilities.
 */
public final class WhatsAppReplyPolicy {
    private static final Duration FREE_TEXT_WINDOW = Duration.ofHours(24);

    private WhatsAppReplyPolicy() {}

    public static Decision decide(Request request) {
        var checked = Objects.requireNonNull(request, "request must not be null");
        if (checked.optedOut()) {
            return Decision.OPTED_OUT;
        }
        if (checked.reply() == Reply.APPROVED_TEMPLATE) {
            return Decision.TEMPLATE_ALLOWED;
        }
        if (checked.lastInboundReplyAt().isPresent()
                && !checked.lastInboundReplyAt().orElseThrow().plus(FREE_TEXT_WINDOW)
                        .isBefore(checked.evaluatedAt())) {
            return Decision.FREE_TEXT_ALLOWED;
        }
        return Decision.TEMPLATE_REQUIRED;
    }

    public record Request(
            Optional<Instant> lastInboundReplyAt,
            boolean optedOut,
            Reply reply,
            Instant evaluatedAt) {
        public Request {
            lastInboundReplyAt = Objects.requireNonNull(
                    lastInboundReplyAt, "lastInboundReplyAt must not be null");
            reply = Objects.requireNonNull(reply, "reply must not be null");
            evaluatedAt = Objects.requireNonNull(evaluatedAt, "evaluatedAt must not be null");
            if (lastInboundReplyAt.isPresent()
                    && lastInboundReplyAt.orElseThrow().isAfter(evaluatedAt)) {
                throw new IllegalArgumentException("lastInboundReplyAt must not be in the future");
            }
        }
    }

    public enum Reply {
        FREE_TEXT,
        APPROVED_TEMPLATE
    }

    public enum Decision {
        FREE_TEXT_ALLOWED,
        TEMPLATE_REQUIRED,
        TEMPLATE_ALLOWED,
        OPTED_OUT
    }
}
