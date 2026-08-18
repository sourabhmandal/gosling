package memory

import (
	"context"
	"sync"

	"github.com/sambhavlabs/gosling/internal/domain/conversation"
)

// Repository is an in-memory thread-safe implementation of conversation.Repository.
type Repository struct {
	mu            sync.RWMutex
	conversations map[string]*conversation.Conversation
}

// NewRepository creates a new in-memory conversation repository.
func NewRepository() *Repository {
	return &Repository{
		conversations: make(map[string]*conversation.Conversation),
	}
}

// Save stores or updates a conversation.
func (r *Repository) Save(ctx context.Context, conv *conversation.Conversation) error {
	if conv == nil {
		return conversation.ErrConversationNotFound
	}

	r.mu.Lock()
	defer r.mu.Unlock()

	r.conversations[conv.ID] = conv
	return nil
}

// GetByID retrieves a conversation by ID.
func (r *Repository) GetByID(ctx context.Context, id string) (*conversation.Conversation, error) {
	r.mu.RLock()
	defer r.mu.RUnlock()

	conv, ok := r.conversations[id]
	if !ok {
		return nil, conversation.ErrConversationNotFound
	}
	return conv, nil
}

// List returns all active conversations.
func (r *Repository) List(ctx context.Context) ([]*conversation.Conversation, error) {
	r.mu.RLock()
	defer r.mu.RUnlock()

	list := make([]*conversation.Conversation, 0, len(r.conversations))
	for _, conv := range r.conversations {
		list = append(list, conv)
	}
	return list, nil
}

// Delete removes a conversation from memory.
func (r *Repository) Delete(ctx context.Context, id string) error {
	r.mu.Lock()
	defer r.mu.Unlock()

	delete(r.conversations, id)
	return nil
}
