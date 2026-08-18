package provider

import (
	"github.com/sambhavlabs/gosling/internal/domain/conversation"
	"github.com/sambhavlabs/gosling/internal/domain/tool"
)

// FinishReason represents why the LLM generation stopped.
type FinishReason string

const (
	FinishReasonStop      FinishReason = "stop"
	FinishReasonToolCalls FinishReason = "tool_calls"
	FinishReasonLength    FinishReason = "length"
	FinishReasonError     FinishReason = "error"
)

// ToolDefinition defines the schema for a tool provided to the LLM.
type ToolDefinition struct {
	Type     string             `json:"type"`
	Function FunctionDefinition `json:"function"`
}

// FunctionDefinition defines the metadata for a callable function.
type FunctionDefinition struct {
	Name        string         `json:"name"`
	Description string         `json:"description"`
	Parameters  map[string]any `json:"parameters"`
}

// FromTool converts a domain Tool into a provider ToolDefinition.
func FromTool(t tool.Tool) ToolDefinition {
	return ToolDefinition{
		Type: "function",
		Function: FunctionDefinition{
			Name:        t.Name(),
			Description: t.Description(),
			Parameters:  t.Parameters(),
		},
	}
}

// TokenUsage contains token consumption metrics.
type TokenUsage struct {
	PromptTokens     int `json:"prompt_tokens"`
	CompletionTokens int `json:"completion_tokens"`
	TotalTokens      int `json:"total_tokens"`
}

// CompletionRequest is the input payload for an LLM provider.
type CompletionRequest struct {
	Model       string                 `json:"model"`
	Messages    []conversation.Message `json:"messages"`
	Tools       []ToolDefinition       `json:"tools,omitempty"`
	Temperature *float64               `json:"temperature,omitempty"`
	MaxTokens   *int                   `json:"max_tokens,omitempty"`
	Stream      bool                   `json:"stream,omitempty"`
}

// CompletionResponse is the result returned by an LLM provider.
type CompletionResponse struct {
	ID           string                  `json:"id"`
	Model        string                  `json:"model"`
	Message      conversation.Message    `json:"message"`
	FinishReason FinishReason            `json:"finish_reason"`
	Usage        TokenUsage              `json:"usage"`
}
