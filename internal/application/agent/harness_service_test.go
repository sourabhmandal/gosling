package agent_test

import (
	"context"
	"testing"

	"github.com/sambhavlabs/gosling/internal/application/agent"
	"github.com/sambhavlabs/gosling/internal/domain/conversation"
	"github.com/sambhavlabs/gosling/internal/domain/provider"
	"github.com/sambhavlabs/gosling/internal/domain/tool"
)

type mockProvider struct {
	responses []*provider.CompletionResponse
	callCount int
}

func (m *mockProvider) Name() string { return "mock" }

func (m *mockProvider) ChatCompletion(ctx context.Context, req provider.CompletionRequest) (*provider.CompletionResponse, error) {
	if m.callCount >= len(m.responses) {
		return &provider.CompletionResponse{
			ID: "resp-default",
			Message: conversation.NewAssistantMessage("resp-default", "Default response", nil),
			FinishReason: provider.FinishReasonStop,
		}, nil
	}
	resp := m.responses[m.callCount]
	m.callCount++
	return resp, nil
}

func (m *mockProvider) StreamCompletion(ctx context.Context, req provider.CompletionRequest, handler provider.StreamHandler) (*provider.CompletionResponse, error) {
	resp, err := m.ChatCompletion(ctx, req)
	if err != nil {
		return nil, err
	}
	if handler != nil && resp.Message.Content != "" {
		_ = handler(provider.StreamChunk{
			ID:           resp.ID,
			DeltaContent: resp.Message.Content,
			FinishReason: resp.FinishReason,
		})
	}
	return resp, nil
}

type echoTool struct{}

func (e *echoTool) Name() string { return "echo_tool" }
func (e *echoTool) Description() string { return "Echoes input" }
func (e *echoTool) Parameters() map[string]any { return map[string]any{"type": "object"} }
func (e *echoTool) Execute(ctx context.Context, args string) (*tool.Result, error) {
	return tool.SuccessResult("echoed: " + args), nil
}

func TestHarnessService_MultiTurnToolExecution(t *testing.T) {
	toolReg := tool.NewRegistry()
	toolReg.MustRegister(&echoTool{})

	// Turn 1: LLM requests tool call
	resp1 := &provider.CompletionResponse{
		ID: "resp-1",
		Message: conversation.NewAssistantMessage(
			"resp-1",
			"Let me check that for you.",
			[]conversation.ToolCall{
				{
					ID:        "tc-1",
					Type:      "function",
					Name:      "echo_tool",
					Arguments: `{"query":"test"}`,
				},
			},
		),
		FinishReason: provider.FinishReasonToolCalls,
	}

	// Turn 2: LLM provides final answer after tool response
	resp2 := &provider.CompletionResponse{
		ID: "resp-2",
		Message: conversation.NewAssistantMessage(
			"resp-2",
			"Here is your final answer based on tool output.",
			nil,
		),
		FinishReason: provider.FinishReasonStop,
	}

	mockP := &mockProvider{
		responses: []*provider.CompletionResponse{resp1, resp2},
	}

	harness := agent.NewHarnessService(mockP, toolReg, agent.HarnessConfig{
		Model:         "test-model",
		Temperature:   0.5,
		MaxIterations: 5,
	})

	conv := conversation.NewConversation("test-conv", "Test")

	finalMsg, err := harness.Run(context.Background(), conv, "User query needing tool", nil)
	if err != nil {
		t.Fatalf("unexpected error running harness: %v", err)
	}

	if finalMsg.Content != "Here is your final answer based on tool output." {
		t.Errorf("unexpected final message content: %s", finalMsg.Content)
	}

	// Verify conversation messages sequence:
	// 1: User message
	// 2: Assistant tool call message
	// 3: Tool response message
	// 4: Assistant final response
	msgs := conv.GetMessages()
	if len(msgs) != 4 {
		t.Fatalf("expected 4 conversation messages, got %d", len(msgs))
	}

	if msgs[0].Role != conversation.RoleUser {
		t.Errorf("expected msg[0] to be user, got %v", msgs[0].Role)
	}
	if msgs[1].Role != conversation.RoleAssistant || len(msgs[1].ToolCalls) != 1 {
		t.Errorf("expected msg[1] to be assistant with 1 tool call")
	}
	if msgs[2].Role != conversation.RoleTool || msgs[2].ToolResult == nil || msgs[2].ToolResult.Content != "echoed: {\"query\":\"test\"}" {
		t.Errorf("expected msg[2] to be tool with echoed content, got %+v", msgs[2])
	}
	if msgs[3].Role != conversation.RoleAssistant {
		t.Errorf("expected msg[3] to be final assistant message")
	}
}
