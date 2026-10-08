package pt.elpesclinic.messaging.api;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Optional;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Test;

class OpenApiContractTest {

    @Test
    void publishesHealthAndNormalizedConnectionStatusContract() throws IOException {
        var contract = openApiContract();
        var document = new ObjectMapper().readTree(contract);

        assertTrue(contract.contains("\"openapi\": \"3.1.0\""));
        assertTrue(contract.contains("\"/health\""));
        assertTrue(contract.contains("\"/api/v1/provider/status\""));
        assertTrue(contract.contains("\"connectionId\""));
        assertTrue(contract.contains("\"capabilities\""));
        assertTrue(contract.contains("\"INVALID_CONTENT_TYPE\""));
        assertTrue(contract.contains("\"UNKNOWN_FIELD\""));
        assertTrue(contract.contains("\"BODY_TOO_LARGE\""));
        assertTrue(contract.contains("\"INVALID_ID\""));
        var send = document.at("/paths/~1api~1v1~1conversations~1{conversationId}~1messages/post");
        assertTrue(send.has("requestBody"));
        assertTrue(send.path("parameters").get(0).has("schema"));
        assertTrue(send.at("/responses/202/content/application~1json/schema").isObject());
        assertTrue(document.at("/components/schemas/HealthResponse").isObject());
        assertTrue(document.at("/components/schemas/ConnectionStatusResponse").isObject());
    }

    @Test
    void servesThePackagedContractAsJson() throws IOException {
        var api = new MessagingApi(
                ApiEnvironment.DEVELOPMENT,
                HealthReport::healthy,
                List::of,
                mutation -> ApiResponse.json(202, null),
                ProviderRuntimeKind.EXTERNAL,
                Optional.empty(),
                128);

        var response = api.handle(ApiRequest.get("/openapi.json"));

        assertTrue(response.statusCode() == 200);
        assertTrue(response.contentType().equals("application/json"));
        assertTrue(new ObjectMapper().readTree((String) response.body()).isObject());
    }

    @Test
    void documentsFictionalDisconnectedUnsupportedConflictAndAmbiguousExamples()
            throws IOException {
        var contract = openApiContract();

        assertExample(contract, "disconnected", "PROVIDER_DISCONNECTED");
        assertExample(contract, "unsupported", "UNSUPPORTED_CAPABILITY");
        assertExample(contract, "conflict", "IDEMPOTENCY_CONFLICT");
        assertExample(contract, "ambiguousTimeout", "PROVIDER_TIMEOUT");
        assertTrue(contract.contains("\"outcomeState\": \"UNKNOWN\""));
        var document = new ObjectMapper().readTree(contract);
        assertTrue(document
                .at("/components/schemas/SendMessageRequest/properties/text/pattern")
                .asText()
                .contains("\\S"));
        assertTrue(document
                .at("/components/schemas/SendMessageRequest/properties/idempotencyKey/pattern")
                .asText()
                .contains("\\S"));
        assertTrue(contract.contains("fictional"));
        assertFalse(contract.toLowerCase().contains("access_token"));
        assertFalse(contract.toLowerCase().contains("phone_number_id"));
        assertFalse(contract.contains("C:\\"));
    }

    @Test
    void documentsClosedSafeInboxReadContracts() throws IOException {
        var contract = openApiContract();
        var document = new ObjectMapper().readTree(contract);

        var conversations = document.at("/paths/~1api~1v1~1conversations/get");
        var history = document.at(
                "/paths/~1api~1v1~1conversations~1{conversationId}~1messages/get");
        assertTrue(conversations.isObject());
        assertTrue(history.isObject());
        assertTrue(conversations.at("/responses/200/content/application~1json/schema").isObject());
        assertTrue(history.at("/responses/200/content/application~1json/schema").isObject());

        for (var schemaName : List.of(
                "ConversationListResponse",
                "ConversationHistoryResponse",
                "ConversationResponse",
                "ContactResponse",
                "LastMessageResponse",
                "MessageResponse",
                "PageResponse")) {
            assertTrue(document.at("/components/schemas/" + schemaName).isObject(), schemaName);
            assertFalse(document.at("/components/schemas/" + schemaName + "/additionalProperties").asBoolean(true));
        }
        assertEquals("date-time", document
                .at("/components/schemas/MessageResponse/properties/serverReceivedAt/format")
                .asText());
        assertTrue(document
                .at("/components/schemas/ConversationResponse/properties/channel/enum")
                .toString()
                .contains("WHATSAPP"));
        assertTrue(contract.contains("INSTAGRAM"));
        assertTrue(contract.contains("MESSENGER"));
        assertTrue(contract.contains("INVALID_QUERY"));
        assertTrue(contract.contains("INVALID_CURSOR"));
        assertTrue(contract.contains("CONVERSATION_NOT_FOUND"));
        assertTrue(contract.contains("conversation-fictional"));
        assertFalse(contract.contains("providerEventReference"));
        assertFalse(contract.contains("providerMessageReference"));
        assertFalse(contract.contains("participantReference"));
    }

    private static String openApiContract() throws IOException {
        try (var input = OpenApiContractTest.class.getResourceAsStream("/openapi.json")) {
            assertNotNull(input, "src/main/resources/openapi.json must be published on the classpath");
            return new String(input.readAllBytes(), StandardCharsets.UTF_8);
        }
    }

    private static void assertExample(String contract, String exampleName, String applicationCode) {
        var start = contract.indexOf("\"" + exampleName + "\"");
        assertTrue(start >= 0, "Missing OpenAPI example: " + exampleName);
        var end = Math.min(contract.length(), start + 600);
        assertTrue(
                contract.substring(start, end).contains("\"code\": \"" + applicationCode + "\""),
                "Example " + exampleName + " must use " + applicationCode);
    }
}
