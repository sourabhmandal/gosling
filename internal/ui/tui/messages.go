package tui

import (
	"github.com/sambhavlabs/gosling/internal/domain/conversation"
	"github.com/sambhavlabs/gosling/internal/domain/tool"
)

// AgentStreamDeltaMsg is emitted when a new token delta arrives from the LLM.
type AgentStreamDeltaMsg struct {
	Delta string
}

// AgentToolStartMsg is emitted when the harness starts executing a tool.
type AgentToolStartMsg struct {
	ToolName  string
	Arguments string
}

// AgentToolEndMsg is emitted when a tool completes execution.
type AgentToolEndMsg struct {
	ToolName string
	Result   *tool.Result
	Err      error
}

// AgentCompletedMsg is emitted when the agent harness run finishes.
type AgentCompletedMsg struct {
	Message *conversation.Message
}

// CommandResultMsg is emitted when a slash command completes.
type CommandResultMsg struct {
	Output string
	IsExit bool
}

// ErrMsg is emitted when an unrecoverable error occurs.
type ErrMsg struct {
	Err error
}
