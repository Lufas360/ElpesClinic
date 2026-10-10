package pt.elpesclinic.messaging.domain;

import static org.junit.jupiter.api.Assertions.assertEquals;

import java.time.Duration;
import java.time.Instant;
import java.util.Optional;
import org.junit.jupiter.api.Test;

class WhatsAppReplyPolicyTest {
    private static final Instant NOW = Instant.parse("2026-09-24T12:00:00Z");

    @Test
    void permitsFreeTextWhenTheRecipientRepliedLessThanTwentyFourHoursAgo() {
        var decision = WhatsAppReplyPolicy.decide(new WhatsAppReplyPolicy.Request(
                Optional.of(NOW.minus(Duration.ofHours(23))),
                false,
                WhatsAppReplyPolicy.Reply.FREE_TEXT,
                NOW));

        assertEquals(WhatsAppReplyPolicy.Decision.FREE_TEXT_ALLOWED, decision);
    }

    @Test
    void requiresATemplateWhenNoInboundReplyExists() {
        var decision = WhatsAppReplyPolicy.decide(new WhatsAppReplyPolicy.Request(
                Optional.empty(), false, WhatsAppReplyPolicy.Reply.FREE_TEXT, NOW));

        assertEquals(WhatsAppReplyPolicy.Decision.TEMPLATE_REQUIRED, decision);
    }

    @Test
    void requiresATemplateWhenTheLatestInboundReplyIsOlderThanTwentyFourHours() {
        var decision = WhatsAppReplyPolicy.decide(new WhatsAppReplyPolicy.Request(
                Optional.of(NOW.minus(Duration.ofHours(24)).minusSeconds(1)),
                false,
                WhatsAppReplyPolicy.Reply.FREE_TEXT,
                NOW));

        assertEquals(WhatsAppReplyPolicy.Decision.TEMPLATE_REQUIRED, decision);
    }

    @Test
    void permitsAnApprovedTemplateAfterTheFreeTextServiceWindowCloses() {
        var decision = WhatsAppReplyPolicy.decide(new WhatsAppReplyPolicy.Request(
                Optional.empty(), false, WhatsAppReplyPolicy.Reply.APPROVED_TEMPLATE, NOW));

        assertEquals(WhatsAppReplyPolicy.Decision.TEMPLATE_ALLOWED, decision);
    }

    @Test
    void rejectsOptedOutRecipientsForFreeTextAndApprovedTemplates() {
        for (var reply : WhatsAppReplyPolicy.Reply.values()) {
            var decision = WhatsAppReplyPolicy.decide(new WhatsAppReplyPolicy.Request(
                    Optional.of(NOW.minus(Duration.ofHours(1))), true, reply, NOW));

            assertEquals(WhatsAppReplyPolicy.Decision.OPTED_OUT, decision);
        }
    }

    @Test
    void treatsExactlyTwentyFourHoursAfterTheLatestInboundReplyAsInsideTheInclusiveServiceWindow() {
        var decision = WhatsAppReplyPolicy.decide(new WhatsAppReplyPolicy.Request(
                Optional.of(NOW.minus(Duration.ofHours(24))),
                false,
                WhatsAppReplyPolicy.Reply.FREE_TEXT,
                NOW));

        assertEquals(WhatsAppReplyPolicy.Decision.FREE_TEXT_ALLOWED, decision);
    }
}
