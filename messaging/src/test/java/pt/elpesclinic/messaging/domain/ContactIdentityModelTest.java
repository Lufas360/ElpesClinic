package pt.elpesclinic.messaging.domain;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;

import java.time.Instant;
import java.util.List;
import org.junit.jupiter.api.Test;

class ContactIdentityModelTest {
    private static final Instant NOW = Instant.parse("2026-09-24T10:00:00Z");

    @Test
    void createsContactWithInternalIdAndUtcTimestamps() {
        var contact = new Contact("contact-1", "Example Person", "website", NOW, NOW);

        assertEquals("contact-1", contact.id());
        assertEquals("Example Person", contact.displayName());
        assertEquals("website", contact.source());
        assertEquals(NOW, contact.createdAt());
        assertEquals(NOW, contact.updatedAt());
    }

    @Test
    void keepsOpportunitiesSeparateFromTheirContact() {
        var contact = new Contact("contact-1", "Example Person", "website", NOW, NOW);
        var first = new Opportunity(
                "opportunity-1", contact.id(), "assessment", "website", NOW, NOW);
        var second = new Opportunity(
                "opportunity-2", contact.id(), "follow-up", "whatsapp", NOW, NOW);

        assertEquals(contact.id(), first.contactId());
        assertEquals(contact.id(), second.contactId());
        assertNotEquals(first.id(), second.id());
    }

    @Test
    void doesNotInferContactLinkFromSharedNameOrAddress() {
        var firstContact = new Contact("contact-1", "Shared Name", "website", NOW, NOW);
        var secondContact = new Contact("contact-2", "Shared Name", "campaign", NOW, NOW);
        var identity = ChannelIdentity.unlinked(
                "identity-1",
                "meta",
                "whatsapp",
                "connection-1",
                "participant-1",
                "Shared Name",
                "whatsapp:test-address",
                NOW);

        assertNotEquals(firstContact.id(), secondContact.id());
        assertNull(identity.contactId());
        assertEquals(LinkState.UNLINKED, identity.linkState());
    }

    @Test
    void namespacesEqualExternalIdsByProviderChannelAndConnection() {
        var first = identity("identity-1", "meta", "whatsapp", "connection-1");
        var otherConnection = identity("identity-2", "meta", "whatsapp", "connection-2");
        var otherProvider = identity("identity-3", "mock", "whatsapp", "connection-1");
        var otherChannel = identity("identity-4", "meta", "instagram", "connection-1");

        assertNotEquals(first.namespaceKey(), otherConnection.namespaceKey());
        assertNotEquals(first.namespaceKey(), otherProvider.namespaceKey());
        assertNotEquals(first.namespaceKey(), otherChannel.namespaceKey());
        assertEquals(2, ChannelIdentityRegistry.register(List.of(first), otherConnection).size());
        assertEquals(2, ChannelIdentityRegistry.register(List.of(first), otherProvider).size());
        assertEquals(2, ChannelIdentityRegistry.register(List.of(first), otherChannel).size());
    }

    @Test
    void rejectsDuplicateIdentityInSameNamespace() {
        var existing = identity("identity-1", "meta", "whatsapp", "connection-1");
        var duplicate = identity("identity-2", "meta", "whatsapp", "connection-1");

        var error = assertThrows(
                IllegalArgumentException.class,
                () -> ChannelIdentityRegistry.register(List.of(existing), duplicate));

        assertFalse(error.getMessage().isBlank());
    }

    @Test
    void rejectsContactReferenceOnUnlinkedIdentity() {
        assertThrows(
                IllegalArgumentException.class,
                () -> new ChannelIdentity(
                        "identity-1",
                        "meta",
                        "whatsapp",
                        "connection-1",
                        "participant-1",
                        null,
                        null,
                        "contact-1",
                        LinkState.UNLINKED,
                        NOW,
                        NOW));
    }

    @Test
    void representsLinkedIdentityWithExplicitContact() {
        var identity = new ChannelIdentity(
                "identity-1",
                "meta",
                "whatsapp",
                "connection-1",
                "participant-1",
                null,
                null,
                "contact-1",
                LinkState.LINKED,
                NOW,
                NOW);

        assertEquals(LinkState.LINKED, identity.linkState());
        assertEquals("contact-1", identity.contactId());
    }

    @Test
    void representsNeedsReviewIdentityWithoutContact() {
        var identity = new ChannelIdentity(
                "identity-1",
                "meta",
                "whatsapp",
                "connection-1",
                "participant-1",
                null,
                null,
                null,
                LinkState.NEEDS_REVIEW,
                NOW,
                NOW);

        assertEquals(LinkState.NEEDS_REVIEW, identity.linkState());
        assertNull(identity.contactId());
    }

    private static ChannelIdentity identity(
            String id, String provider, String channel, String connectionId) {
        return ChannelIdentity.unlinked(
                id,
                provider,
                channel,
                connectionId,
                "participant-1",
                null,
                null,
                NOW);
    }
}
