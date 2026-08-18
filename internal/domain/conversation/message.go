package conversation

import (
	"errors"
	"time"
)

// Role represents the author of a message in a conversation.
type Role string

const (
	RoleSystem    Role = "system"
	RoleUser      Role = "user"
	RoleAssistant Role = "assistant"
	RoleTool      Role = "tool"
)

// IsValid checks if the role is a recognized conversation role.
func (r Role) IsValid() bool {
	switch r {
	case RoleSystem, RoleUser, RoleAssistant, RoleTool:
		return true
	default:
		return false
	}
}

// String returns the string representation of the role.
func (r Role) String() string {
	return string(r)
}

// ToolCall represents an intent by the assistant to invoke a tool.
type ToolCall struct {
	ID        string `json:"id"`
	Type      string `json:"type"`
	Name      string `json:"name"`
	Arguments string `json:"arguments"`
}

// ToolResult represents the output of an executed tool call.
type ToolResult struct {
	ToolCallID string `json:"tool_call_id"`
	Name       string `json:"name"`
	Content    string `json:"content"`
	IsError    bool   `json:"is_error,omitempty"`
}

// Message is an individual message in a conversation.
type Message struct {
	ID         string       `json:"id"`
	Role       Role         `json:"role"`
	Content    string       `json:"content"`
	ToolCalls  []ToolCall   `json:"tool_calls,omitempty"`
	ToolResult *ToolResult  `json:"tool_result,omitempty"`
	CreatedAt  time.Time    `json:"created_at"`
	Metadata   map[string]any `json:"metadata,omitempty"`
}

var (
	ErrEmptyContent = errors.New("message content cannot be empty")
	ErrInvalidRole  = errors.New("invalid message role")
)

// NewSystemMessage creates a new system instruction message.
func NewSystemMessage(id, content string) (Message, error) {
	if content == "" {
		return Message{}, ErrEmptyContent
	}
	return Message{
		ID:        id,
		Role:      RoleSystem,
		Content:   content,
		CreatedAt: time.Now(),
	}, nil
}

// NewUserMessage creates a new user query message.
func NewUserMessage(id, content string) (Message, error) {
	if content == "" {
		return Message{}, ErrEmptyContent
	}
	return Message{
		ID:        id,
		Role:      RoleUser,
		Content:   content,
		CreatedAt: time.Now(),
	}, nil
}

// NewAssistantMessage creates a new assistant response message.
func NewAssistantMessage(id, content string, toolCalls []ToolCall) Message {
	return Message{
		ID:        id,
		Role:      RoleAssistant,
		Content:   content,
		ToolCalls: toolCalls,
		CreatedAt: time.Now(),
	}
}

// NewToolMessage creates a new tool output message.
func NewToolMessage(id string, result ToolResult) Message {
	return Message{
		ID:         id,
		Role:       RoleTool,
		Content:    result.Content,
		ToolResult: &result,
		CreatedAt:  time.Now(),
	}
}
