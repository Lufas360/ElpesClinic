package pt.elpesclinic.messaging.inbox;

public final class InvalidCursorException extends RuntimeException {
    public InvalidCursorException() {
        super("The cursor is invalid");
    }
}
