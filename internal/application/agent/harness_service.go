package agent

import (
	"context"
	"fmt"
	"sync/atomic"
	"time"

	"github.com/sambhavlabs/gosling/internal/domain/conversation"
	"github.com/sambhavlabs/gosling/internal/domain/provider"
	"github.com/sambhavlabs/gosling/internal/domain/tool"
)

// AgentEventListener receives live events during the agentic execution cycle.
type AgentEventListener interface {
	OnStreamDelta(delta string)
	OnToolCallStart(toolName string, args string)
	OnToolCallEnd(toolName string, result *tool.Result, err error)
}

// HarnessConfig configures the agent harness loop.
type HarnessConfig struct {
	Model         string
	Temperature   float64
	MaxIterations int
}

// HarnessService coordinates autonomous agent iterations, tool calling, and LLM conversations.
type HarnessService struct {
	provider     provider.Provider
	toolRegistry *tool.Registry
	config       HarnessConfig
	msgIDSeq     uint64
}

// NewHarnessService creates a new HarnessService.
func NewHarnessService(
	p provider.Provider,
	tr *tool.Registry,
	cfg HarnessConfig,
) *HarnessService {
	if cfg.MaxIterations <= 0 {
		cfg.MaxIterations = 10
	}
	return &HarnessService{
		provider:     p,
		toolRegistry: tr,
		config:       cfg,
	}
}

// Run executes the agentic harness loop for a user query.
func (s *HarnessService) Run(
	ctx context.Context,
	conv *conversation.Conversation,
	userPrompt string,
	listener AgentEventListener,
) (*conversation.Message, error) {
	if userPrompt != "" {
		userMsgID := s.nextID("msg-user")
		uMsg, err := conversation.NewUserMessage(userMsgID, userPrompt)
		if err != nil {
			return nil, err
		}
		conv.AddMessage(uMsg)
	}

	for iter := 0; iter < s.config.MaxIterations; iter++ {
		select {
		case <-ctx.Done():
			return nil, ctx.Err()
		default:
		}

		// Prepare tools
		var toolDefs []provider.ToolDefinition
		if s.toolRegistry != nil {
			for _, t := range s.toolRegistry.List() {
				toolDefs = append(toolDefs, provider.FromTool(t))
			}
		}

		req := provider.CompletionRequest{
			Model:       s.config.Model,
			Messages:    conv.GetMessages(),
			Tools:       toolDefs,
			Temperature: &s.config.Temperature,
		}

		var resp *provider.CompletionResponse
		var err error

		if listener != nil {
			resp, err = s.provider.StreamCompletion(ctx, req, func(chunk provider.StreamChunk) error {
				if chunk.DeltaContent != "" {
					listener.OnStreamDelta(chunk.DeltaContent)
				}
				return nil
			})
		} else {
			resp, err = s.provider.ChatCompletion(ctx, req)
		}

		if err != nil {
			return nil, fmt.Errorf("llm completion error at step %d: %w", iter+1, err)
		}

		if resp.Message.ID == "" {
			resp.Message.ID = s.nextID("msg-asst")
		}

		conv.AddMessage(resp.Message)

		// Check if tools need to be executed
		if len(resp.Message.ToolCalls) == 0 {
			// Finished execution
			return &resp.Message, nil
		}

		// Execute each requested tool call
		for _, tc := range resp.Message.ToolCalls {
			if listener != nil {
				listener.OnToolCallStart(tc.Name, tc.Arguments)
			}

			t, ok := s.toolRegistry.Get(tc.Name)
			var res *tool.Result
			var toolErr error

			if !ok {
				toolErr = fmt.Errorf("tool '%s' not found", tc.Name)
				res = tool.ErrorResult(toolErr.Error())
			} else {
				res, toolErr = t.Execute(ctx, tc.Arguments)
				if toolErr != nil {
					res = tool.ErrorResult(fmt.Sprintf("tool execution failed: %v", toolErr))
				}
			}

			if listener != nil {
				listener.OnToolCallEnd(tc.Name, res, toolErr)
			}

			toolMsg := conversation.NewToolMessage(
				s.nextID("msg-tool"),
				conversation.ToolResult{
					ToolCallID: tc.ID,
					Name:       tc.Name,
					Content:    res.Content,
					IsError:    res.IsError,
				},
			)
			conv.AddMessage(toolMsg)
		}
	}

	return nil, fmt.Errorf("reached maximum iteration limit of %d", s.config.MaxIterations)
}

func (s *HarnessService) nextID(prefix string) string {
	val := atomic.AddUint64(&s.msgIDSeq, 1)
	return fmt.Sprintf("%s-%d-%d", prefix, time.Now().UnixMilli(), val)
}
