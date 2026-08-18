package tui

import (
	"context"
	"fmt"
	"strings"
	"time"

	"github.com/charmbracelet/bubbles/textarea"
	"github.com/charmbracelet/bubbles/viewport"
	tea "github.com/charmbracelet/bubbletea"
	"github.com/charmbracelet/lipgloss"
	"github.com/sambhavlabs/gosling/internal/application/session"
	"github.com/sambhavlabs/gosling/internal/domain/conversation"
	"github.com/sambhavlabs/gosling/internal/domain/tool"
)

const (
	minInputHeight = 3
	maxInputHeight = 6
)

// Model represents the Bubble Tea TUI state.
type Model struct {
	sessionService *session.SessionService
	viewport       viewport.Model
	textarea       textarea.Model
	ready          bool
	width          int
	height         int
	statusMessage  string
	isBusy         bool
	streamingText  strings.Builder
	eventChan      chan tea.Msg
}

// NewModel initializes the Bubble Tea Model with a SessionService.
func NewModel(sessionService *session.SessionService) Model {
	ta := textarea.New()
	ta.Placeholder = "Type a message or /command… (Enter=send · Tab=autocomplete · Esc=quit)"
	ta.ShowLineNumbers = false
	ta.SetHeight(minInputHeight)
	ta.Focus()

	return Model{
		sessionService: sessionService,
		textarea:       ta,
		eventChan:      make(chan tea.Msg, 64),
	}
}

// Init starts the textarea cursor blink.
func (m Model) Init() tea.Cmd {
	return textarea.Blink
}

// Update handles all UI events, keypresses, and background agent messages.
func (m Model) Update(msg tea.Msg) (tea.Model, tea.Cmd) {
	switch msg := msg.(type) {
	case tea.WindowSizeMsg:
		m.width = msg.Width
		m.height = msg.Height
		m.recalcViewport()
		return m, nil

	case tea.KeyMsg:
		switch msg.String() {
		case "ctrl+c", "esc":
			return m, tea.Quit

		case "enter":
			if m.isBusy {
				return m, nil
			}
			return m.handleSubmit()

		case "ctrl+n", "ctrl+j":
			m.textarea.InsertString("\n")
			m.resizeInput()
			return m, nil

		case "tab":
			m.autocomplete()
			m.resizeInput()
			return m, nil

		case "ctrl+l":
			m.sessionService.Conversation().Clear(true)
			m.refreshViewport(true)
			return m, nil

		case "pgup", "pgdown":
			var vpCmd tea.Cmd
			m.viewport, vpCmd = m.viewport.Update(msg)
			return m, vpCmd

		default:
			var taCmd tea.Cmd
			m.textarea, taCmd = m.textarea.Update(msg)
			m.resizeInput()
			return m, taCmd
		}

	case AgentStreamDeltaMsg:
		m.streamingText.WriteString(msg.Delta)
		m.statusMessage = "AI is responding..."
		m.refreshViewport(false)
		return m, m.listenForEvents()

	case AgentToolStartMsg:
		m.statusMessage = fmt.Sprintf("🔧 Running tool: %s(%s)...", msg.ToolName, msg.Arguments)
		m.refreshViewport(false)
		return m, m.listenForEvents()

	case AgentToolEndMsg:
		if msg.Err != nil {
			m.statusMessage = fmt.Sprintf("❌ Tool %s failed: %v", msg.ToolName, msg.Err)
		} else {
			m.statusMessage = fmt.Sprintf("✓ Tool %s completed", msg.ToolName)
		}
		m.refreshViewport(false)
		return m, m.listenForEvents()

	case AgentCompletedMsg:
		m.isBusy = false
		m.statusMessage = ""
		m.streamingText.Reset()
		m.refreshViewport(false)
		return m, nil

	case CommandResultMsg:
		m.isBusy = false
		if msg.IsExit {
			return m, tea.Quit
		}
		if msg.Output != "" {
			m.sessionService.Conversation().AddMessage(conversation.Message{
				Role:      conversation.RoleSystem,
				Content:   msg.Output,
				CreatedAt: time.Now(),
			})
		}
		m.statusMessage = ""
		m.refreshViewport(false)
		return m, nil

	case ErrMsg:
		m.isBusy = false
		m.statusMessage = ""
		m.sessionService.Conversation().AddMessage(conversation.Message{
			Role:      conversation.RoleSystem,
			Content:   fmt.Sprintf("Error: %v", msg.Err),
			CreatedAt: time.Now(),
		})
		m.refreshViewport(false)
		return m, nil
	}

	return m, nil
}

func (m *Model) handleSubmit() (tea.Model, tea.Cmd) {
	input := strings.TrimSpace(m.textarea.Value())
	if input == "" {
		return m, nil
	}

	m.textarea.Reset()
	m.resizeInput()

	if m.sessionService.IsSlashCommand(input) {
		m.isBusy = true
		m.statusMessage = "Executing command..."

		isExit := strings.HasPrefix(input, "/exit")
		return m, func() tea.Msg {
			ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
			defer cancel()

			out, err := m.sessionService.ExecuteSlashCommand(ctx, input)
			if err != nil {
				return ErrMsg{Err: err}
			}
			return CommandResultMsg{
				Output: out,
				IsExit: isExit,
			}
		}
	}

	m.isBusy = true
	m.statusMessage = "Thinking..."
	m.streamingText.Reset()
	m.refreshViewport(false)

	// Launch background agent harness with live streaming into eventChan
	ch := m.eventChan
	go func() {
		ctx, cancel := context.WithTimeout(context.Background(), 180*time.Second)
		defer cancel()

		listener := &channelEventListener{ch: ch}
		msg, err := m.sessionService.ProcessPrompt(ctx, input, listener)
		if err != nil {
			ch <- ErrMsg{Err: err}
			return
		}
		ch <- AgentCompletedMsg{Message: msg}
	}()

	return m, m.listenForEvents()
}

func (m Model) listenForEvents() tea.Cmd {
	return func() tea.Msg {
		return <-m.eventChan
	}
}

type channelEventListener struct {
	ch chan<- tea.Msg
}

func (l *channelEventListener) OnStreamDelta(delta string) {
	l.ch <- AgentStreamDeltaMsg{Delta: delta}
}

func (l *channelEventListener) OnToolCallStart(toolName string, args string) {
	l.ch <- AgentToolStartMsg{ToolName: toolName, Arguments: args}
}

func (l *channelEventListener) OnToolCallEnd(toolName string, result *tool.Result, err error) {
	l.ch <- AgentToolEndMsg{ToolName: toolName, Result: result, Err: err}
}

func (m *Model) autocomplete() {
	val := m.textarea.Value()
	if val == "" {
		return
	}

	splitAt := strings.LastIndexAny(val, " \n\t") + 1
	prefix := val[splitAt:]
	if prefix == "" {
		return
	}

	candidates := m.sessionService.Autocomplete(prefix)
	if len(candidates) == 1 {
		m.textarea.SetValue(val[:splitAt] + candidates[0])
	}
}

func (m *Model) resizeInput() {
	lines := strings.Count(m.textarea.Value(), "\n") + 1
	h := lines
	if h < minInputHeight {
		h = minInputHeight
	}
	if h > maxInputHeight {
		h = maxInputHeight
	}
	if h != m.textarea.Height() {
		m.textarea.SetHeight(h)
		m.recalcViewport()
	}
}

func (m *Model) recalcViewport() {
	if m.width <= 0 || m.height <= 0 {
		return
	}

	headerHeight := 1
	statusBarHeight := 1
	inputHeight := m.textarea.Height() + 2
	vpHeight := m.height - headerHeight - statusBarHeight - inputHeight - 2
	if vpHeight < 1 {
		vpHeight = 1
	}

	if !m.ready {
		m.viewport = viewport.New(m.width-2, vpHeight)
		m.ready = true
	} else {
		m.viewport.Width = m.width - 2
		m.viewport.Height = vpHeight
	}

	m.textarea.SetWidth(m.width - 4)
	m.refreshViewport(false)
}

func (m *Model) refreshViewport(gotoTop bool) {
	m.viewport.SetContent(m.renderMessages())
	if gotoTop {
		m.viewport.GotoTop()
	} else {
		m.viewport.GotoBottom()
	}
}

func (m *Model) renderMessages() string {
	var b strings.Builder
	msgs := m.sessionService.Conversation().GetMessages()

	for i, msg := range msgs {
		if i > 0 {
			b.WriteString("\n\n")
		}

		switch msg.Role {
		case conversation.RoleUser:
			b.WriteString(UserLabelStyle.Render("you") + "\n" + msg.Content)

		case conversation.RoleAssistant:
			b.WriteString(AILabelStyle.Render("gosling") + "\n" + msg.Content)
			if len(msg.ToolCalls) > 0 {
				for _, tc := range msg.ToolCalls {
					b.WriteString(fmt.Sprintf("\n  ↳ [tool_call: %s(%s)]", tc.Name, tc.Arguments))
				}
			}

		case conversation.RoleTool:
			if msg.ToolResult != nil {
				label := ToolLabelStyle.Render(fmt.Sprintf("tool (%s)", msg.ToolResult.Name))
				b.WriteString(label + "\n" + msg.ToolResult.Content)
			} else {
				b.WriteString(ToolLabelStyle.Render("tool") + "\n" + msg.Content)
			}

		case conversation.RoleSystem:
			b.WriteString(SysLabelStyle.Render("· " + msg.Content))
		}
	}

	if m.isBusy && m.streamingText.Len() > 0 {
		b.WriteString("\n\n" + AILabelStyle.Render("gosling (streaming...)") + "\n" + m.streamingText.String())
	}

	return b.String()
}

func (m *Model) renderHeader() string {
	title := HeaderStyle.Render("Gosling AI Harness")
	hintText := HintStyle.Render("Enter=send · Tab=autocomplete · Ctrl+L=clear · Esc=quit")
	gap := m.width - lipgloss.Width(title) - lipgloss.Width(hintText) - 2
	if gap < 1 {
		gap = 1
	}
	return title + strings.Repeat(" ", gap) + hintText
}

func (m *Model) renderStatusBar() string {
	if m.statusMessage != "" {
		return StatusStyle.Render(m.statusMessage)
	}
	return ""
}

func (m *Model) renderInputTopBorder(bodyWidth int) string {
	b := lipgloss.RoundedBorder()
	borderStyle := lipgloss.NewStyle().Foreground(lipgloss.Color("240"))

	innerWidth := bodyWidth - lipgloss.Width(b.TopLeft) - lipgloss.Width(b.TopRight)
	if innerWidth < 0 {
		innerWidth = 0
	}

	lineCount := strings.Count(m.textarea.Value(), "\n") + 1
	label := LineCountStyle.Render(fmt.Sprintf(" ^ %d lines ", lineCount))
	labelW := lipgloss.Width(label)

	leftFill := 1
	rightFill := innerWidth - leftFill - labelW
	if rightFill < 0 {
		rightFill = 0
	}

	return borderStyle.Render(b.TopLeft) +
		borderStyle.Render(strings.Repeat(b.Top, leftFill)) +
		label +
		borderStyle.Render(strings.Repeat(b.Top, rightFill)) +
		borderStyle.Render(b.TopRight)
}

// View renders the TUI frame.
func (m Model) View() string {
	if !m.ready {
		return "Initializing Gosling..."
	}

	header := m.renderHeader()
	statusBar := m.renderStatusBar()

	inputBody := InputBoxStyle.Render(m.textarea.View())
	inputTop := m.renderInputTopBorder(lipgloss.Width(inputBody))
	inputBlock := lipgloss.JoinVertical(lipgloss.Left, inputTop, inputBody)

	viewportContent := ViewportBoxStyle.Render(m.viewport.View())

	elements := []string{header, viewportContent}
	if statusBar != "" {
		elements = append(elements, statusBar)
	}
	elements = append(elements, inputBlock)

	return lipgloss.JoinVertical(lipgloss.Left, elements...)
}
