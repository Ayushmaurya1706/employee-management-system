import json
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.utils import timezone
from app.rag import query_rag
from .models import Employee, Conversation, ChatMessage

def _get_authenticated_employee(request):
    """
    Helper to retrieve the authenticated active employee from session.
    """
    employee_id = request.session.get('employee_id')
    if not employee_id:
        return None
    try:
        employee = Employee.objects.get(Employee_ID=employee_id)
        if employee.Status.lower() in ['inactive', 'deactivated']:
            return None
        return employee
    except Employee.DoesNotExist:
        return None

def chat_api(request):
    """
    API endpoint: POST /api/chat/
    Receives JSON: { "question": "...", "conversation_id": 123 (optional) }
    Returns JSON: { "answer": "...", "conversation_id": 123, "conversation_title": "...", "status": "success" }
    """
    if request.method != 'POST':
        return JsonResponse({"error": "Only POST requests are allowed.", "status": "error"}, status=405)

    # 1. Identify logged in employee from session before processing payload
    employee = _get_authenticated_employee(request)
    if not employee:
        return JsonResponse({"error": "Please log in to chat with the AI Assistant.", "status": "error"}, status=401)

    try:
        data = json.loads(request.body.decode('utf-8'))
        question = data.get('question', '').strip()
        requested_conv_id = data.get('conversation_id')

        if not question:
            return JsonResponse({"error": "Question cannot be empty.", "status": "error"}, status=400)

        # 2. Get or create conversation associated with THIS employee
        conversation = None
        if requested_conv_id:
            try:
                conversation = Conversation.objects.get(id=requested_conv_id, employee=employee)
            except Conversation.DoesNotExist:
                return JsonResponse({"error": "Conversation not found or access denied.", "status": "error"}, status=404)

        is_new_chat = False
        if not conversation:
            is_new_chat = True
            conversation = Conversation.objects.create(
                employee=employee,
                title="New Chat"
            )

        # 3. Retrieve recent conversation history for LLM context (up to last 6 messages)
        past_msgs = conversation.messages.all().order_by('timestamp')
        recent_history = [
            {"role": m.sender, "content": m.message}
            for m in past_msgs[max(0, past_msgs.count() - 6):]
        ]

        # 4. Save User message to database
        ChatMessage.objects.create(
            conversation=conversation,
            sender='user',
            message=question
        )

        # 5. Call RAG pipeline with policy context and conversation history
        answer = query_rag(question, conversation_history=recent_history)

        # 6. Save AI response to database
        ChatMessage.objects.create(
            conversation=conversation,
            sender='assistant',
            message=answer
        )

        # 7. Automatic naming: if title is still default "New Chat" or "New Conversation",
        # generate title from the first question (concise, under 50 chars)
        if conversation.title in ["New Chat", "New Conversation"]:
            clean_title = (question[:45] + '...') if len(question) > 45 else question
            conversation.title = clean_title.strip()

        # Update updated_at timestamp
        conversation.save()

        return JsonResponse({
            "question": question,
            "answer": answer,
            "conversation_id": conversation.id,
            "conversation_title": conversation.title,
            "status": "success"
        })

    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON format.", "status": "error"}, status=400)
    except Exception as e:
        return JsonResponse({"error": str(e), "status": "error"}, status=500)


def list_conversations(request):
    """
    GET /api/conversations/
    Return conversations belonging only to the authenticated employee, ordered by updated_at descending.
    """
    if request.method != 'GET':
        return JsonResponse({"error": "Method not allowed.", "status": "error"}, status=405)

    employee = _get_authenticated_employee(request)
    if not employee:
        return JsonResponse({"error": "Unauthorized.", "conversations": []}, status=401)

    convs = employee.conversations.all().order_by('-updated_at')
    data = [
        {
            "id": c.id,
            "title": c.title,
            "created_at": c.created_at.strftime("%Y-%m-%d %H:%M"),
            "updated_at": c.updated_at.strftime("%Y-%m-%d %H:%M")
        }
        for c in convs
    ]
    return JsonResponse({"conversations": data, "status": "success"}, status=200)


def create_conversation(request):
    """
    POST /api/conversations/new/
    Create a new conversation for the authenticated employee with initial title "New Chat".
    """
    if request.method != 'POST':
        return JsonResponse({"error": "Method not allowed.", "status": "error"}, status=405)

    employee = _get_authenticated_employee(request)
    if not employee:
        return JsonResponse({"error": "Unauthorized.", "status": "error"}, status=401)

    conv = Conversation.objects.create(
        employee=employee,
        title="New Chat"
    )
    return JsonResponse({
        "conversation_id": conv.id,
        "title": conv.title,
        "created_at": conv.created_at.strftime("%Y-%m-%d %H:%M"),
        "status": "success"
    }, status=201)


def get_conversation_detail(request, conv_id):
    """
    GET /api/conversations/<conv_id>/
    Fetch all messages for the specified conversation in chronological order.
    """
    if request.method != 'GET':
        return JsonResponse({"error": "Method not allowed.", "status": "error"}, status=405)

    employee = _get_authenticated_employee(request)
    if not employee:
        return JsonResponse({"error": "Unauthorized.", "messages": []}, status=401)

    try:
        conversation = Conversation.objects.get(id=conv_id, employee=employee)
    except Conversation.DoesNotExist:
        return JsonResponse({"error": "Conversation not found or access denied.", "status": "error"}, status=404)

    msgs = conversation.messages.all().order_by('timestamp')
    return JsonResponse({
        "conversation_id": conversation.id,
        "title": conversation.title,
        "messages": [
            {
                "id": m.id,
                "sender": m.sender,
                "message": m.message,
                "time": timezone.localtime(m.timestamp).strftime('%I:%M %p')
            }
            for m in msgs
        ],
        "status": "success"
    }, status=200)


def rename_conversation(request, conv_id):
    """
    POST /api/conversations/<conv_id>/rename/
    Rename a conversation belonging to the authenticated employee (max 50 chars).
    """
    if request.method != 'POST':
        return JsonResponse({"error": "Method not allowed.", "status": "error"}, status=405)

    employee = _get_authenticated_employee(request)
    if not employee:
        return JsonResponse({"error": "Unauthorized.", "status": "error"}, status=401)

    try:
        conversation = Conversation.objects.get(id=conv_id, employee=employee)
    except Conversation.DoesNotExist:
        return JsonResponse({"error": "Conversation not found or access denied.", "status": "error"}, status=404)

    try:
        data = json.loads(request.body.decode('utf-8'))
    except Exception:
        data = request.POST

    new_title = data.get('title', '').strip()
    if not new_title:
        return JsonResponse({"error": "Title cannot be empty.", "status": "error"}, status=400)

    # Trim to 50 characters
    clean_title = new_title[:50].strip()
    conversation.title = clean_title
    conversation.save()

    return JsonResponse({
        "conversation_id": conversation.id,
        "title": conversation.title,
        "status": "success"
    }, status=200)


def delete_conversation(request, conv_id):
    """
    POST /api/conversations/<conv_id>/delete/
    Delete a conversation and its messages belonging to the authenticated employee.
    """
    if request.method != 'POST':
        return JsonResponse({"error": "Method not allowed.", "status": "error"}, status=405)

    employee = _get_authenticated_employee(request)
    if not employee:
        return JsonResponse({"error": "Unauthorized.", "status": "error"}, status=401)

    try:
        conversation = Conversation.objects.get(id=conv_id, employee=employee)
    except Conversation.DoesNotExist:
        return JsonResponse({"error": "Conversation not found or access denied.", "status": "error"}, status=404)

    conversation.delete()
    return JsonResponse({"status": "success", "message": "Conversation deleted successfully."}, status=200)


