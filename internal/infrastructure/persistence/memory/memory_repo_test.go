package memory_test

import (
	"context"
	"testing"

	"github.com/sambhavlabs/gosling/internal/domain/conversation"
	"github.com/sambhavlabs/gosling/internal/infrastructure/persistence/memory"
)

func TestMemoryRepository(t *testing.T) {
	repo := memory.NewRepository()
	ctx := context.Background()

	conv := conversation.NewConversation("conv-1", "Test Conversation")
	msg, _ := conversation.NewUserMessage("m1", "Hello")
	conv.AddMessage(msg)

	// Save
	if err := repo.Save(ctx, conv); err != nil {
		t.Fatalf("failed to save conversation: %v", err)
	}

	// GetByID
	retrieved, err := repo.GetByID(ctx, "conv-1")
	if err != nil {
		t.Fatalf("failed to retrieve conversation: %v", err)
	}
	if retrieved.Title != "Test Conversation" || retrieved.Count() != 1 {
		t.Errorf("retrieved conversation mismatch: %+v", retrieved)
	}

	// List
	list, err := repo.List(ctx)
	if err != nil {
		t.Fatalf("failed to list conversations: %v", err)
	}
	if len(list) != 1 {
		t.Errorf("expected 1 conversation in list, got %d", len(list))
	}

	// Delete
	if err := repo.Delete(ctx, "conv-1"); err != nil {
		t.Fatalf("failed to delete conversation: %v", err)
	}

	_, err = repo.GetByID(ctx, "conv-1")
	if err != conversation.ErrConversationNotFound {
		t.Errorf("expected ErrConversationNotFound after deletion, got %v", err)
	}
}
