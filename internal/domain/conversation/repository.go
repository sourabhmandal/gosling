package conversation

import (
	"context"
)

// Repository defines the port for persisting and retrieving conversations.
type Repository interface {
	Save(ctx context.Context, conv *Conversation) error
	GetByID(ctx context.Context, id string) (*Conversation, error)
	List(ctx context.Context) ([]*Conversation, error)
	Delete(ctx context.Context, id string) error
}
