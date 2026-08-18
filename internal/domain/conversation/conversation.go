package conversation

import (
	"errors"
	"sync"
	"time"
)

var (
	ErrMessageNotFound      = errors.New("message not found")
	ErrConversationNotFound = errors.New("conversation not found")
)

// Conversation represents an aggregate root for a multi-turn chat session.
type Conversation struct {
	mu        sync.RWMutex
	ID        string    `json:"id"`
	Title     string    `json:"title"`
	Messages  []Message `json:"messages"`
	CreatedAt time.Time `json:"created_at"`
	UpdatedAt time.Time `json:"updated_at"`
}

// NewConversation initializes a new Conversation aggregate.
func NewConversation(id, title string) *Conversation {
	now := time.Now()
	return &Conversation{
		ID:        id,
		Title:     title,
		Messages:  make([]Message, 0),
		CreatedAt: now,
		UpdatedAt: now,
	}
}

// AddMessage appends a message to the conversation and updates timestamps.
func (c *Conversation) AddMessage(msg Message) {
	c.mu.Lock()
	defer c.mu.Unlock()

	if msg.CreatedAt.IsZero() {
		msg.CreatedAt = time.Now()
	}
	c.Messages = append(c.Messages, msg)
	c.UpdatedAt = time.Now()
}

// GetMessages returns a safe snapshot of messages in the conversation.
func (c *Conversation) GetMessages() []Message {
	c.mu.RLock()
	defer c.mu.RUnlock()

	msgs := make([]Message, len(c.Messages))
	copy(msgs, c.Messages)
	return msgs
}

// Clear removes all messages or resets to system prompt.
func (c *Conversation) Clear(keepSystem bool) {
	c.mu.Lock()
	defer c.mu.Unlock()

	if !keepSystem {
		c.Messages = make([]Message, 0)
		c.UpdatedAt = time.Now()
		return
	}

	var kept []Message
	for _, m := range c.Messages {
		if m.Role == RoleSystem {
			kept = append(kept, m)
		}
	}
	c.Messages = kept
	c.UpdatedAt = time.Now()
}

// LastMessage returns the most recent message in the conversation, if any.
func (c *Conversation) LastMessage() (Message, bool) {
	c.mu.RLock()
	defer c.mu.RUnlock()

	if len(c.Messages) == 0 {
		return Message{}, false
	}
	return c.Messages[len(c.Messages)-1], true
}

// Count returns the total number of messages in the conversation.
func (c *Conversation) Count() int {
	c.mu.RLock()
	defer c.mu.RUnlock()
	return len(c.Messages)
}
