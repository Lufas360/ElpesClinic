package pt.elpesclinic.messaging.domain;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;

import java.time.Instant;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;
import java.util.Optional;
import org.junit.jupiter.api.Test;

class IdentityLinkAuthorizationTest {
    private static final Instant NOW = Instant.parse("2026-09-24T10:00:00Z");
    private static final String ACTOR_ID = "staff-example-1";
    private static final String AUTHORIZED_SESSION = "session-authorized-example";

    @Test
    void deniesSignedOutRevokedAndInsufficientAccessWithoutRevealingRecords() {
        var service = new IdentityLinkMutationService(
                IdentityLinkAuthorizationTest::authorizeSession,
                identityId -> {
                    throw new AssertionError("Denied requests must not look up an identity");
                },
                contactId -> {
                    throw new AssertionError("Denied requests must not look up a contact");
                });
        var deniedSessions = Arrays.asList(
                null, "session-revoked-example", "session-limited-example");
        var requests = List.of(
                IdentityLinkMutation.link("identity-existing", "contact-existing", 0),
                IdentityLinkMutation.link("identity-missing", "contact-missing", 0),
                IdentityLinkMutation.unlink("identity-existing", 0));

        for (var sessionId : deniedSessions) {
            for (var request : requests) {
                var result = service.mutate(sessionId, request, NOW);

                assertEquals(LinkMutationResult.accessDenied(), result);
                assertNull(result.identity());
                assertNull(result.auditRecord());
            }
        }
    }

    @Test
    void acceptedLinkUnlinkAndRelinkReturnContentFreeUtcAuditData() {
        var unlinked = identity(null, LinkState.UNLINKED, 0);
        var linkedToFirst = identity("contact-1", LinkState.LINKED, 1);

        assertAcceptedMutation(
                unlinked,
                IdentityLinkMutation.link(unlinked.id(), "contact-1", unlinked.version()),
                LinkState.LINKED,
                "contact-1");
        assertAcceptedMutation(
                linkedToFirst,
                IdentityLinkMutation.unlink(linkedToFirst.id(), linkedToFirst.version()),
                LinkState.UNLINKED,
                null);
        assertAcceptedMutation(
                linkedToFirst,
                IdentityLinkMutation.link(linkedToFirst.id(), "contact-2", linkedToFirst.version()),
                LinkState.LINKED,
                "contact-2");
    }

    private static void assertAcceptedMutation(
            ChannelIdentity prior,
            IdentityLinkMutation mutation,
            LinkState expectedState,
            String expectedContactId) {
        var service = new IdentityLinkMutationService(
                IdentityLinkAuthorizationTest::authorizeSession,
                identityId -> identityId.equals(prior.id())
                        ? Optional.of(prior)
                        : Optional.empty(),
                contactId -> contactId.equals("contact-1") || contactId.equals("contact-2"));

        var result = service.mutate(AUTHORIZED_SESSION, mutation, NOW);

        assertEquals(LinkMutationResult.Status.ACCEPTED, result.status());
        assertNotNull(result.identity());
        assertEquals(expectedState, result.identity().linkState());
        assertEquals(expectedContactId, result.identity().contactId());

        var audit = result.auditRecord();
        assertNotNull(audit);
        assertEquals(ACTOR_ID, audit.actorId());
        assertEquals(prior.id(), audit.identityId());
        assertEquals(prior.linkState(), audit.priorState().linkState());
        assertEquals(prior.contactId(), audit.priorState().contactId());
        assertEquals(expectedState, audit.newState().linkState());
        assertEquals(expectedContactId, audit.newState().contactId());
        assertEquals(NOW, audit.occurredAt());
        assertEquals("Z", audit.occurredAt().toString().substring(19));
        assertFalse(Arrays.stream(audit.getClass().getDeclaredFields())
                .map(field -> field.getName().toLowerCase(Locale.ROOT))
                .anyMatch(name -> name.contains("message") || name.contains("body")));
    }

    private static IdentityLinkAuthorizer.Decision authorizeSession(String sessionId) {
        if (sessionId == null) {
            return IdentityLinkAuthorizer.Decision.signedOut();
        }
        return switch (sessionId) {
            case AUTHORIZED_SESSION -> IdentityLinkAuthorizer.Decision.authorized(ACTOR_ID);
            case "session-revoked-example" -> IdentityLinkAuthorizer.Decision.revoked();
            default -> IdentityLinkAuthorizer.Decision.insufficientPermission();
        };
    }

    private static ChannelIdentity identity(
            String contactId, LinkState linkState, long version) {
        return new ChannelIdentity(
                "identity-1",
                "meta",
                "whatsapp",
                "connection-1",
                "participant-1",
                null,
                null,
                contactId,
                linkState,
                NOW.minusSeconds(60),
                NOW.minusSeconds(60),
                version);
    }
}
