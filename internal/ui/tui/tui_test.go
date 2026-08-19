package tui_test

import (
	"testing"

	tea "github.com/charmbracelet/bubbletea"
	"github.com/sambhavlabs/gosling/internal/application/session"
	"github.com/sambhavlabs/gosling/internal/domain/command"
	"github.com/sambhavlabs/gosling/internal/domain/conversation"
	"github.com/sambhavlabs/gosling/internal/ui/tui"
)

func TestTUIModel_Lifecycle(t *testing.T) {
	conv := conversation.NewConversation("test-conv", "Test TUI")
	conv.AddMessage(conversation.Message{
		Role:    conversation.RoleSystem,
		Content: "Welcome to Gosling",
	})
	cmdReg := command.NewRegistry()
	sessionService := session.NewSessionService(conv, cmdReg, nil)

	model := tui.NewModel(sessionService)

	// Check Init
	initCmd := model.Init()
	if initCmd == nil {
		t.Errorf("expected non-nil Init cmd")
	}

	// Send WindowSizeMsg
	m, _ := model.Update(tea.WindowSizeMsg{Width: 100, Height: 30})
	viewStr := m.View()

	if viewStr == "" {
		t.Errorf("expected rendered view, got empty string")
	}

	// Send Esc key
	_, quitCmd := m.Update(tea.KeyMsg{Type: tea.KeyEsc})
	if quitCmd == nil {
		t.Errorf("expected tea.Quit on Esc key")
	}
}
