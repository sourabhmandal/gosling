package provider

import (
	"github.com/sambhavlabs/gosling/internal/domain/conversation"
)

// StreamChunk represents an incremental delta during streaming.
type StreamChunk struct {
	ID           string                  `json:"id"`
	DeltaContent string                  `json:"delta_content"`
	ToolCalls    []conversation.ToolCall `json:"tool_calls,omitempty"`
	FinishReason FinishReason            `json:"finish_reason,omitempty"`
}

// StreamHandler is a callback function invoked for each token / chunk.
type StreamHandler func(chunk StreamChunk) error
