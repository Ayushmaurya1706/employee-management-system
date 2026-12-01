document.addEventListener('DOMContentLoaded', () => {
    // Helper to get CSRF cookie or window token
    function getCsrfToken() {
        if (window.CSRF_TOKEN) return window.CSRF_TOKEN;
        const match = document.cookie.match(/csrftoken=([^;]+)/);
        return match ? match[1] : '';
    }
    const chatForm = document.getElementById('chatForm');
    const chatInput = document.getElementById('chatInput');
    const sendBtn = document.getElementById('sendBtn');
    const chatMessages = document.getElementById('chatMessages');
    const promptChips = document.querySelectorAll('.prompt-chip');
    const newChatBtn = document.getElementById('newChatBtn');
    const convList = document.getElementById('convList');
    const activeChatTitle = document.getElementById('activeChatTitle');

    // Sidebar Mobile Toggle
    const toggleSidebarBtn = document.getElementById('toggleSidebarBtn');
    const chatSidebar = document.getElementById('chatSidebar');

    // Modal elements
    const renameModal = document.getElementById('renameModal');
    const renameInput = document.getElementById('renameInput');
    const cancelRenameBtn = document.getElementById('cancelRenameBtn');
    const saveRenameBtn = document.getElementById('saveRenameBtn');

    const deleteModal = document.getElementById('deleteModal');
    const deleteModalText = document.getElementById('deleteModalText');
    const cancelDeleteBtn = document.getElementById('cancelDeleteBtn');
    const confirmDeleteBtn = document.getElementById('confirmDeleteBtn');

    let currentConversationId = chatMessages.dataset.currentConv ? parseInt(chatMessages.dataset.currentConv) : null;
    let pendingActionConvId = null;

    // Mobile Sidebar Toggle
    if (toggleSidebarBtn && chatSidebar) {
        toggleSidebarBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            chatSidebar.classList.toggle('open');
        });

        document.addEventListener('click', (e) => {
            if (!chatSidebar.contains(e.target) && !toggleSidebarBtn.contains(e.target)) {
                chatSidebar.classList.remove('open');
            }
        });
    }

    // Helper: format current time (e.g. 10:45 AM)
    function getCurrentTime() {
        const now = new Date();
        return now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    }

    // Scroll chat area to bottom
    function scrollToBottom() {
        chatMessages.scrollTop = chatMessages.scrollHeight;
    }

    scrollToBottom();

    // Escape HTML to prevent XSS injection
    function escapeHtml(string) {
        if (!string) return '';
        const div = document.createElement('div');
        div.innerText = string;
        return div.innerHTML;
    }

    // Format basic Markdown
    function formatMarkdown(text) {
        let formatted = escapeHtml(text);
        formatted = formatted.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
        formatted = formatted.replace(/\n/g, '<br>');
        return formatted;
    }

    // Append message to UI
    function appendMessage(sender, text, isError = false, timeString = null) {
        const greeting = document.getElementById('initialGreeting');
        if (greeting && sender === 'user') {
            greeting.remove();
        }

        const row = document.createElement('div');
        row.className = `message-row ${sender}`;

        const isUser = sender === 'user';
        const iconName = isUser ? 'user' : 'bot';
        const avatarClass = isUser ? 'user-avatar' : 'assistant-avatar';

        const errorStyle = isError ? 'style="border-color: #ef4444; color: #dc2626;"' : '';
        const displayTime = timeString || getCurrentTime();

        row.innerHTML = `
            <div class="message-avatar ${avatarClass}">
                <i data-lucide="${iconName}" style="width: 18px; height: 18px;"></i>
            </div>
            <div class="message-content-wrapper">
                <div class="message-bubble" ${errorStyle}>${formatMarkdown(text)}</div>
                <div class="message-time">${displayTime}</div>
            </div>
        `;

        chatMessages.appendChild(row);

        if (window.lucide) {
            window.lucide.createIcons({ root: row });
        }

        scrollToBottom();
    }

    // Typing indicator
    function showTypingIndicator() {
        const indicator = document.createElement('div');
        indicator.className = 'message-row assistant';
        indicator.id = 'typingIndicator';

        indicator.innerHTML = `
            <div class="message-avatar assistant-avatar">
                <i data-lucide="bot" style="width: 18px; height: 18px;"></i>
            </div>
            <div class="message-content-wrapper">
                <div class="typing-bubble">
                    <span class="typing-dot"></span>
                    <span class="typing-dot"></span>
                    <span class="typing-dot"></span>
                </div>
            </div>
        `;

        chatMessages.appendChild(indicator);

        if (window.lucide) {
            window.lucide.createIcons({ root: indicator });
        }

        scrollToBottom();
    }

    function removeTypingIndicator() {
        const indicator = document.getElementById('typingIndicator');
        if (indicator) {
            indicator.remove();
        }
    }

    // Close all open dropdown menus
    function closeAllDropdowns() {
        document.querySelectorAll('.conv-menu-dropdown.show').forEach(d => d.classList.remove('show'));
        document.querySelectorAll('.conv-options-btn.active').forEach(b => b.classList.remove('active'));
    }

    document.addEventListener('click', () => closeAllDropdowns());

    // Attach event listeners to a conversation item wrapper
    function attachConvItemEvents(wrapper) {
        const convId = parseInt(wrapper.getAttribute('data-conv-id'));
        const btn = wrapper.querySelector('.conv-item-btn');
        const optionsBtn = wrapper.querySelector('.conv-options-btn');
        const dropdown = wrapper.querySelector('.conv-menu-dropdown');
        const renameBtn = wrapper.querySelector('.rename-btn');
        const deleteBtn = wrapper.querySelector('.delete-btn');

        // Click to load conversation
        btn.addEventListener('click', (e) => {
            e.stopPropagation();
            closeAllDropdowns();
            const title = wrapper.querySelector('.conv-title-text').innerText;
            loadConversation(convId, title, wrapper);
            if (chatSidebar) chatSidebar.classList.remove('open');
        });

        // 3-Dot Options button click
        if (optionsBtn && dropdown) {
            optionsBtn.addEventListener('click', (e) => {
                e.stopPropagation();
                const isAlreadyOpen = dropdown.classList.contains('show');
                closeAllDropdowns();
                if (!isAlreadyOpen) {
                    dropdown.classList.add('show');
                    optionsBtn.classList.add('active');
                }
            });
        }

        // Rename Action
        if (renameBtn) {
            renameBtn.addEventListener('click', (e) => {
                e.stopPropagation();
                closeAllDropdowns();
                pendingActionConvId = convId;
                const currentTitle = wrapper.querySelector('.conv-title-text').innerText;
                renameInput.value = currentTitle;
                renameModal.style.display = 'flex';
                renameInput.focus();
            });
        }

        // Delete Action
        if (deleteBtn) {
            deleteBtn.addEventListener('click', (e) => {
                e.stopPropagation();
                closeAllDropdowns();
                pendingActionConvId = convId;
                const currentTitle = wrapper.querySelector('.conv-title-text').innerText;
                deleteModalText.innerHTML = `Are you sure you want to delete <strong>"${escapeHtml(currentTitle)}"</strong>? This cannot be undone.`;
                deleteModal.style.display = 'flex';
            });
        }
    }

    // Attach to existing rendered items on page load
    document.querySelectorAll('.conv-item-wrapper').forEach(wrapper => {
        attachConvItemEvents(wrapper);
    });

    // Create a new conversation item DOM element
    function createConvItemElement(convId, title, isActive = false) {
        const wrapper = document.createElement('div');
        wrapper.className = `conv-item-wrapper ${isActive ? 'active' : ''}`;
        wrapper.setAttribute('data-conv-id', convId);
        wrapper.innerHTML = `
            <button type="button" class="conv-item-btn" title="${escapeHtml(title)}">
                <i data-lucide="message-square" class="conv-icon"></i>
                <span class="conv-title-text">${escapeHtml(title)}</span>
            </button>
            <button type="button" class="conv-options-btn" title="Conversation Options">
                <i data-lucide="more-vertical" style="width: 14px; height: 14px;"></i>
            </button>
            <div class="conv-menu-dropdown">
                <button type="button" class="conv-menu-item rename-btn">
                    <i data-lucide="edit-3" style="width: 13px; height: 13px;"></i>
                    <span>Rename</span>
                </button>
                <button type="button" class="conv-menu-item delete delete-btn">
                    <i data-lucide="trash-2" style="width: 13px; height: 13px;"></i>
                    <span>Delete</span>
                </button>
            </div>
        `;
        attachConvItemEvents(wrapper);
        return wrapper;
    }

    // Update conversation sidebar list
    function updateSidebarWithNewConv(convId, title) {
        const placeholder = document.getElementById('noConvPlaceholder');
        if (placeholder) {
            placeholder.remove();
        }

        document.querySelectorAll('.conv-item-wrapper').forEach(b => b.classList.remove('active'));

        let wrapper = document.querySelector(`.conv-item-wrapper[data-conv-id="${convId}"]`);
        if (!wrapper) {
            wrapper = createConvItemElement(convId, title, true);
            convList.insertBefore(wrapper, convList.firstChild);

            if (window.lucide) {
                window.lucide.createIcons({ root: wrapper });
            }
        } else {
            wrapper.classList.add('active');
            const titleSpan = wrapper.querySelector('.conv-title-text');
            if (titleSpan) titleSpan.innerText = title;
            // Move to top of list
            convList.insertBefore(wrapper, convList.firstChild);
        }

        if (activeChatTitle) {
            activeChatTitle.innerText = title;
        }
    }

    // Call real RAG backend API with conversation tracking
    async function sendQuestionToRAG(question) {
        try {
            const payload = { question: question };
            if (currentConversationId) {
                payload.conversation_id = currentConversationId;
            }

            const response = await fetch('/api/chat/', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': getCsrfToken()
                },
                body: JSON.stringify(payload)
            });

            if (!response.ok) {
                const errData = await response.json().catch(() => ({}));
                throw new Error(errData.error || `Server error (${response.status})`);
            }

            const data = await response.json();

            // Update conversation state & title
            if (data.conversation_id) {
                currentConversationId = data.conversation_id;
                chatMessages.dataset.currentConv = currentConversationId;
                updateSidebarWithNewConv(data.conversation_id, data.conversation_title || question);
            }

            return data.answer || "I could not find an answer in the policy documents.";
        } catch (error) {
            console.error("Chatbot API Error:", error);
            throw error;
        }
    }

    // Load past messages for an existing conversation
    async function loadConversation(convId, title, wrapperElement) {
        if (currentConversationId === convId) return;

        currentConversationId = convId;
        chatMessages.dataset.currentConv = convId;

        document.querySelectorAll('.conv-item-wrapper').forEach(b => b.classList.remove('active'));
        if (wrapperElement) {
            wrapperElement.classList.add('active');
        }

        if (activeChatTitle) {
            activeChatTitle.innerText = title;
        }

        chatMessages.innerHTML = '';
        showTypingIndicator();

        try {
            const res = await fetch(`/api/conversations/${convId}/`);
            removeTypingIndicator();

            if (!res.ok) {
                throw new Error("Could not load conversation history.");
            }

            const data = await res.json();
            if (data.messages && data.messages.length > 0) {
                data.messages.forEach(m => {
                    appendMessage(m.sender, m.message, false, m.time);
                });
            } else {
                appendMessage('assistant', `Welcome back to this conversation! Ask any question about company policies.`);
            }
        } catch (err) {
            removeTypingIndicator();
            appendMessage('assistant', `Error loading conversation: ${err.message}`, true);
        }
    }

    // Handle "New Chat" click
    if (newChatBtn) {
        newChatBtn.addEventListener('click', async () => {
            try {
                // Call /api/conversations/new/ to create new thread
                const res = await fetch('/api/conversations/new/', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': getCsrfToken()
                    }
                });

                if (res.ok) {
                    const data = await res.json();
                    currentConversationId = data.conversation_id;
                    chatMessages.dataset.currentConv = currentConversationId;
                    updateSidebarWithNewConv(data.conversation_id, data.title || "New Chat");
                } else {
                    currentConversationId = null;
                    chatMessages.dataset.currentConv = '';
                    document.querySelectorAll('.conv-item-wrapper').forEach(b => b.classList.remove('active'));
                }
            } catch (e) {
                currentConversationId = null;
                chatMessages.dataset.currentConv = '';
                document.querySelectorAll('.conv-item-wrapper').forEach(b => b.classList.remove('active'));
            }

            if (activeChatTitle) {
                activeChatTitle.innerText = "New Chat";
            }

            chatMessages.innerHTML = `
                <div class="message-row assistant" id="initialGreeting">
                    <div class="message-avatar assistant-avatar">
                        <i data-lucide="bot" style="width: 18px; height: 18px;"></i>
                    </div>
                    <div class="message-content-wrapper">
                        <div class="message-bubble">
                            Started a <strong>New Conversation</strong>. Ask me anything about our <strong>Leave Policy</strong>, <strong>Work From Home Policy</strong>, or <strong>IT Security Policy</strong>!
                        </div>
                        <div class="message-time">Just now</div>
                    </div>
                </div>
            `;

            if (window.lucide) {
                window.lucide.createIcons({ root: chatMessages });
            }

            chatInput.value = '';
            chatInput.focus();
            if (chatSidebar) chatSidebar.classList.remove('open');
        });
    }

    // Rename Modal Handlers
    if (cancelRenameBtn) {
        cancelRenameBtn.addEventListener('click', () => {
            renameModal.style.display = 'none';
            pendingActionConvId = null;
        });
    }

    if (saveRenameBtn) {
        saveRenameBtn.addEventListener('click', async () => {
            const newTitle = renameInput.value.trim();
            if (!newTitle) {
                alert('Please enter a valid title.');
                return;
            }
            if (!pendingActionConvId) return;

            try {
                const res = await fetch(`/api/conversations/${pendingActionConvId}/rename/`, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': getCsrfToken()
                    },
                    body: JSON.stringify({ title: newTitle })
                });

                if (!res.ok) {
                    const err = await res.json().catch(() => ({}));
                    throw new Error(err.error || 'Failed to rename conversation');
                }

                const data = await res.json();
                const wrapper = document.querySelector(`.conv-item-wrapper[data-conv-id="${pendingActionConvId}"]`);
                if (wrapper) {
                    const titleSpan = wrapper.querySelector('.conv-title-text');
                    if (titleSpan) titleSpan.innerText = data.title;
                    const btn = wrapper.querySelector('.conv-item-btn');
                    if (btn) btn.title = data.title;
                }

                if (currentConversationId === pendingActionConvId && activeChatTitle) {
                    activeChatTitle.innerText = data.title;
                }

                renameModal.style.display = 'none';
                pendingActionConvId = null;
            } catch (err) {
                alert(err.message);
            }
        });
    }

    // Delete Modal Handlers
    if (cancelDeleteBtn) {
        cancelDeleteBtn.addEventListener('click', () => {
            deleteModal.style.display = 'none';
            pendingActionConvId = null;
        });
    }

    if (confirmDeleteBtn) {
        confirmDeleteBtn.addEventListener('click', async () => {
            if (!pendingActionConvId) return;
            const targetId = pendingActionConvId;

            try {
                const res = await fetch(`/api/conversations/${targetId}/delete/`, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': getCsrfToken()
                    }
                });

                if (!res.ok) {
                    const err = await res.json().catch(() => ({}));
                    throw new Error(err.error || 'Failed to delete conversation');
                }

                // Remove wrapper element from DOM
                const wrapper = document.querySelector(`.conv-item-wrapper[data-conv-id="${targetId}"]`);
                if (wrapper) {
                    wrapper.remove();
                }

                // If deleted was active, start fresh or open next
                if (currentConversationId === targetId) {
                    const nextWrapper = convList.querySelector('.conv-item-wrapper');
                    if (nextWrapper) {
                        const nextId = parseInt(nextWrapper.getAttribute('data-conv-id'));
                        const nextTitle = nextWrapper.querySelector('.conv-title-text').innerText;
                        loadConversation(nextId, nextTitle, nextWrapper);
                    } else {
                        // Empty state
                        currentConversationId = null;
                        chatMessages.dataset.currentConv = '';
                        if (activeChatTitle) activeChatTitle.innerText = "TechNova AI Policy Assistant";
                        chatMessages.innerHTML = `
                            <div class="message-row assistant" id="initialGreeting">
                                <div class="message-avatar assistant-avatar">
                                    <i data-lucide="bot" style="width: 18px; height: 18px;"></i>
                                </div>
                                <div class="message-content-wrapper">
                                    <div class="message-bubble">
                                        All previous chats deleted. Ask a question to start a new discussion!
                                    </div>
                                    <div class="message-time">Just now</div>
                                </div>
                            </div>
                        `;
                        if (window.lucide) window.lucide.createIcons({ root: chatMessages });
                    }
                }

                deleteModal.style.display = 'none';
                pendingActionConvId = null;
            } catch (err) {
                alert(err.message);
            }
        });
    }

    // Close modals on Escape key
    window.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
            if (renameModal) renameModal.style.display = 'none';
            if (deleteModal) deleteModal.style.display = 'none';
            closeAllDropdowns();
        }
    });

    // Handle send action
    async function handleSend() {
        const text = chatInput.value.trim();
        if (!text) return;

        // 1. Append user message to UI
        appendMessage('user', text);
        chatInput.value = '';
        chatInput.disabled = true;
        sendBtn.disabled = true;

        // 2. Show typing indicator
        showTypingIndicator();

        try {
            // 3. Real RAG API call with persistent database storage & context
            const answer = await sendQuestionToRAG(text);
            removeTypingIndicator();
            appendMessage('assistant', answer);
        } catch (error) {
            removeTypingIndicator();
            appendMessage('assistant', `Error connecting to RAG assistant: ${error.message}`, true);
        } finally {
            chatInput.disabled = false;
            sendBtn.disabled = false;
            chatInput.focus();
        }
    }

    // Form submit listener (handles both Enter and Send button)
    chatForm.addEventListener('submit', (e) => {
        e.preventDefault();
        handleSend();
    });

    // Suggested question chips
    promptChips.forEach(chip => {
        chip.addEventListener('click', () => {
            const question = chip.getAttribute('data-question');
            chatInput.value = question;
            chatForm.dispatchEvent(new Event('submit'));
        });
    });

    // Initial focus on input
    chatInput.focus();
});
