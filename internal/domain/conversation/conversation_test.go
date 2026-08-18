package conversation_test

import (
	"testing"

	"github.com/sambhavlabs/gosling/internal/domain/conversation"
)

func TestConversation_AddMessage(t *testing.T) {
	conv := conversation.NewConversation("conv-1", "Test Session")

	sysMsg, err := conversation.NewSystemMessage("m1", "You are Gosling.")
	if err != nil {
		t.Fatalf("unexpected error creating system message: %v", err)
	}
	conv.AddMessage(sysMsg)

	userMsg, err := conversation.NewUserMessage("m2", "Hello assistant")
	if err != nil {
		t.Fatalf("unexpected error creating user message: %v", err)
	}
	conv.AddMessage(userMsg)

	if conv.Count() != 2 {
		t.Errorf("expected 2 messages, got %d", conv.Count())
	}

	last, ok := conv.LastMessage()
	if !ok || last.ID != "m2" {
		t.Errorf("expected last message m2, got %+v", last)
	}

	// Test clear keeping system message
	conv.Clear(true)
	if conv.Count() != 1 {
		t.Errorf("expected 1 message after clear(keepSystem=true), got %d", conv.Count())
	}
	remaining := conv.GetMessages()
	if remaining[0].Role != conversation.RoleSystem {
		t.Errorf("expected remaining message to be system, got %v", remaining[0].Role)
	}

	// Test full clear
	conv.Clear(false)
	if conv.Count() != 0 {
		t.Errorf("expected 0 messages after clear(false), got %d", conv.Count())
	}
}

func TestMessage_Validation(t *testing.T) {
	_, err := conversation.NewUserMessage("m1", "")
	if err != conversation.ErrEmptyContent {
		t.Errorf("expected ErrEmptyContent, got %v", err)
	}

	_, err = conversation.NewSystemMessage("m2", "")
	if err != conversation.ErrEmptyContent {
		t.Errorf("expected ErrEmptyContent, got %v", err)
	}
}
