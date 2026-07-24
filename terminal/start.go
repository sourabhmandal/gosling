package terminal

import (
	"fmt"
	"strings"
	"time"

	"github.com/charmbracelet/bubbles/textarea"
	"github.com/charmbracelet/bubbles/viewport"
	tea "github.com/charmbracelet/bubbletea"
	"github.com/charmbracelet/lipgloss"
)

// --- Styles & Constants ---

var (
	headerStyle = lipgloss.NewStyle().
		Bold(true).
		Foreground(lipgloss.Color("14")) // cyan
)

var (
	hintStyle = lipgloss.NewStyle().
		Foreground(lipgloss.Color("240"))
)

var (
	userLabelStyle = lipgloss.NewStyle().
			Bold(true).
			Foreground(lipgloss.Color("11")) // yellow

	aiLabelStyle = lipgloss.NewStyle().
			Bold(true).
			Foreground(lipgloss.Color("10")) // green

	sysLabelStyle = lipgloss.NewStyle().
			Foreground(lipgloss.Color("13")) // magenta

	lineCountStyle = lipgloss.NewStyle().
			Bold(true).
			Foreground(lipgloss.Color("3")) // amber

	inputBoxStyle = lipgloss.NewStyle().
			Border(lipgloss.RoundedBorder()).
			BorderTop(false). // Top border is hand-drawn in renderInputTopBorder
			BorderForeground(lipgloss.Color("240"))
)

var (
	viewportBoxStyle = lipgloss.NewStyle() // Minimal padding set to zero for maximum space
)

const (
	minInputHeight = 3
	maxInputHeight = 6
)

// --- Data Structures ---

type role int

const (
	roleUser role = iota
	roleAI
	roleSystem
)

type chatMessage struct {
	role role
	text string
}

// terminal is the bubbletea application state.
type terminal struct {
	viewport               viewport.Model
	textarea               textarea.Model
	messages               []chatMessage
	ready                  bool
	width                  int
	height                 int
	autocompleteCandidates []string
}

// --- Initialization ---

// StartTerminal initializes the terminal model with a starting system message.
func StartTerminal(startMessage string, autocompleteCandidates []string) terminal {
	ta := textarea.New()
	ta.Placeholder = "Type a message… (Enter=send · Ctrl+N/Ctrl+J=newline · Tab=autocomplete · Ctrl+L=clear · PgUp/PgDn=scroll · Esc=quit)"
	ta.ShowLineNumbers = false
	ta.SetHeight(3)
	ta.Focus()

	return terminal{
		textarea: ta,
		messages: []chatMessage{
			{role: roleSystem, text: startMessage},
		},
		autocompleteCandidates: autocompleteCandidates,
	}
}

// --- Message Handling Functions (Methods on terminal) ---

// submit sends the current input box contents as a user message and
// appends a placeholder for the AI's reply.
func (m *terminal) submit() {
	input := strings.TrimSpace(m.textarea.Value())
	if input == "" {
		return
	}
	m.messages = append(m.messages, chatMessage{role: roleUser, text: input})

	// Placeholder for AI response
	m.messages = append(m.messages, chatMessage{role: roleAI, text: "Thinking..."})

	m.textarea.Reset()
	m.resizeInput()
	m.viewport.SetContent(m.renderMessages())
	m.viewport.GotoBottom()
}

// clearScreen resets the visible conversation history (Ctrl+L).
func (m *terminal) clearScreen() {
	m.messages = []chatMessage{{role: roleSystem, text: "Screen cleared"}}
	m.viewport.SetContent(m.renderMessages())
	m.viewport.GotoTop()
}

// autocomplete completes the last whitespace-delimited token in the
// input box against autocompleteCandidates (Tab).
func (m *terminal) autocomplete() {
	val := m.textarea.Value()
	if val == "" {
		return
	}

	splitAt := strings.LastIndexAny(val, " \n\t") + 1
	prefix := val[splitAt:]
	if prefix == "" {
		return
	}

	var match string
	matches := 0
	for _, c := range m.autocompleteCandidates {
		if strings.HasPrefix(c, prefix) {
			match = c
			matches++
		}
	}
	if matches != 1 {
		return // no match, or ambiguous — leave input untouched
	}

	m.textarea.SetValue(val[:splitAt] + match)
}

// resizeInput adjusts the textarea height to fit the current line count,
// respecting min/max constraints.
func (m *terminal) resizeInput() {
	lines := strings.Count(m.textarea.Value(), "\n") + 1
	h := lines
	if h < minInputHeight {
		h = minInputHeight
	}
	if h > maxInputHeight {
		h = maxInputHeight
	}
	if h == m.textarea.Height() {
		return
	}
	m.textarea.SetHeight(h)
}

// recalcViewportHeight calculates the required height for the viewport based on
// terminal dimensions and input box size. This is now used correctly in View().
func (m *terminal) recalcViewportHeight() {
	if !m.ready {
		return
	}
	headerHeight := 1
	inputHeight := m.textarea.Height() + 2 // Input height + padding/border estimate
	vpHeight := m.height - headerHeight - inputHeight - 2
	if vpHeight < 1 {
		vpHeight = 1
	}
	m.viewport.Height = vpHeight
}

// renderMessages generates the string representation of the chat history.
func (m *terminal) renderMessages() string {
	var b strings.Builder
	for i, msg := range m.messages {
		if i > 0 {
			b.WriteString("\n\n") // Add spacing between messages
		}
		switch msg.role {
		case roleUser:
			b.WriteString(userLabelStyle.Render("you") + "\n" + msg.text)
		case roleAI:
			b.WriteString(aiLabelStyle.Render("ai") + "\n" + msg.text)
		case roleSystem:
			// System messages are prefixed with a dot for visual separation
			b.WriteString(sysLabelStyle.Render("· " + msg.text))
		}
	}
	return b.String()
}

// renderHeader builds the static top bar (title and keybindings).
func (m *terminal) renderHeader() string {
	title := headerStyle.Render("AI Coding Agent")
	hintText := hintStyle.Render("Enter=send · Ctrl+N/Ctrl+J=newline · Tab=autocomplete · Ctrl+L=clear · PgUp/PgDn=scroll · Esc=quit")
	return title + hintText
}

// renderInputTopBorder hand-draws the input box's top border line to embed line count.
func (m *terminal) renderInputTopBorder(bodyWidth int) string {
	b := lipgloss.RoundedBorder()
	borderStyle := lipgloss.NewStyle().Foreground(lipgloss.Color("240"))

	// Calculate available inner width for content
	innerWidth := bodyWidth - lipgloss.Width(b.TopLeft) - lipgloss.Width(b.TopRight)
	if innerWidth < 0 {
		innerWidth = 0
	}

	lineCount := strings.Count(m.textarea.Value(), "\n") + 1

	// Logic to place line count: attempt to center it or prioritize fitting
	label := lineCountStyle.Render(fmt.Sprintf(" ^ %d lines ", lineCount))
	labelW := lipgloss.Width(label)

	// Simplified centering logic (prioritizing space)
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

// View renders the entire terminal frame.
func (m *terminal) View() string {
	if !m.ready {
		return "initializing…"
	}

	header := m.renderHeader()

	// Render Input Box Content and its custom top border
	inputBody := inputBoxStyle.Render(m.textarea.View())
	inputTop := m.renderInputTopBorder(lipgloss.Width(inputBody))
	inputBlock := lipgloss.JoinVertical(lipgloss.Left, inputTop, inputBody)

	// Render Viewport (Chat History)
	viewportContent := viewportBoxStyle.Render(m.viewport.View())

	return lipgloss.JoinVertical(
		lipgloss.Left,
		header,
		viewportContent,
		inputBlock,
	)
}

// --- Update Loop ---
type tickMsg time.Time

func tickCmd() tea.Cmd {
	return tea.Tick(time.Second/30, func(t time.Time) tea.Msg {
		return tickMsg(t)
	})
}

func (m terminal) Init() tea.Cmd {
	return tea.Batch(
		textarea.Blink,
		tickCmd(),
	)
}

func (m *terminal) Update(msg tea.Msg) (tea.Model, tea.Cmd) {
	switch msg := msg.(type) {
	case tea.WindowSizeMsg:
		m.width = msg.Width
		m.height = msg.Height

		// Recalculate viewport size based on new dimensions
		headerHeight := 1
		inputHeight := m.textarea.Height() + 2 // Input height + padding/border estimate
		vpHeight := m.height - headerHeight - inputHeight - 2
		if vpHeight < 1 {
			vpHeight = 1
		}

		if !m.ready {
			// First time setup: initialize viewport
			m.viewport = viewport.New(m.width-2, vpHeight)
			m.viewport.SetContent(m.renderMessages())
			m.ready = true
		} else {
			// Subsequent updates: resize existing viewport
			m.viewport.Width = m.width - 2
			m.viewport.Height = vpHeight
		}

		m.textarea.SetWidth(m.width - 4)
		m.viewport.GotoBottom()
		return m, nil

	case tea.KeyMsg:
		switch msg.String() {
		case "ctrl+c", "esc":
			return m, tea.Quit

		case "enter":
			m.submit()
			return m, nil // Handled submission completely

		case "ctrl+n", "ctrl+j":
			m.textarea.InsertString("\n")
			m.resizeInput()
			return m, nil

		case "tab":
			m.autocomplete()
			m.resizeInput()
			return m, nil

		case "ctrl+l":
			m.clearScreen()
			return m, nil

		case "pgup", "pgdown":
			var vpCmd tea.Cmd
			m.viewport, vpCmd = m.viewport.Update(msg)
			return m, vpCmd

		// All other key presses are handled by the textarea update
		default:
			var taCmd tea.Cmd
			m.textarea, taCmd = m.textarea.Update(msg)
			m.resizeInput()
			return m, taCmd
		}
	}

	return m, nil
}
