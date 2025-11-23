from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db.models import Count
from django.core.cache import cache
from django.views.decorators.cache import cache_page
from .models import Client, Message, Mailing, MailingAttempt
from .forms import ClientForm, MessageForm, MailingForm
from .services import send_mailing
from django.views.generic import DetailView
from django.contrib.auth.mixins import LoginRequiredMixin


def owner_or_manager_required(model_class):
    def decorator(view_func):
        def wrapped_view(request, *args, **kwargs):
            if not request.user.is_authenticated:
                messages.error(request, 'Для выполнения этого действия необходимо авторизоваться')
                return redirect('users:login')

            obj = get_object_or_404(model_class, pk=kwargs['pk'])
            is_manager = request.user.groups.filter(name='Managers').exists()
            is_owner = obj.owner == request.user

            if not (is_owner or is_manager):
                messages.error(request, 'У вас нет прав для этого действия')
                return redirect(f'{model_class.__name__.lower()}_list')
            return view_func(request, *args, **kwargs)

        return wrapped_view

    return decorator


@cache_page(60 * 5)
def home(request):
    cache_key = f'home_stats_{request.user.id if request.user.is_authenticated else "anon"}'
    stats = cache.get(cache_key)

    if not stats:
        if request.user.is_authenticated:
            if request.user.groups.filter(name='Managers').exists():
                total_mailings = Mailing.objects.count()
                active_mailings = Mailing.objects.filter(status='started').count()
                unique_clients = Client.objects.distinct().count()
                total_users = User.objects.filter(is_active=True).count()

                attempts = MailingAttempt.objects.all()
                successful_attempts = attempts.filter(status='success').count()
                failed_attempts = attempts.filter(status='failed').count()

                completed_mailings = Mailing.objects.filter(status='completed').count()
                disabled_mailings = Mailing.objects.filter(status='disabled').count()
            else:
                total_mailings = Mailing.objects.filter(owner=request.user).count()
                active_mailings = Mailing.objects.filter(owner=request.user, status='started').count()
                unique_clients = Client.objects.filter(owner=request.user).distinct().count()
                total_users = None

                user_mailings = Mailing.objects.filter(owner=request.user)
                attempts = MailingAttempt.objects.filter(mailing__in=user_mailings)
                successful_attempts = attempts.filter(status='success').count()
                failed_attempts = attempts.filter(status='failed').count()

                completed_mailings = Mailing.objects.filter(owner=request.user, status='completed').count()
                disabled_mailings = Mailing.objects.filter(owner=request.user, status='disabled').count()
        else:
            total_mailings = 0
            active_mailings = 0
            unique_clients = 0
            total_users = None
            successful_attempts = 0
            failed_attempts = 0
            completed_mailings = 0
            disabled_mailings = 0

        stats = {
            'total_mailings': total_mailings,
            'active_mailings': active_mailings,
            'unique_clients': unique_clients,
            'total_users': total_users,
            'successful_attempts': successful_attempts,
            'failed_attempts': failed_attempts,
            'completed_mailings': completed_mailings,
            'disabled_mailings': disabled_mailings,
        }
        cache.set(cache_key, stats, 60 * 5)

    return render(request, 'mes/home.html', stats)


@login_required
def client_list(request):
    cache_key = f'clients_{request.user.id}'
    clients = cache.get(cache_key)

    if not clients:
        if request.user.groups.filter(name='Managers').exists():
            clients = Client.objects.all()
        else:
            clients = Client.objects.filter(owner=request.user)
        cache.set(cache_key, clients, 60 * 2)

    return render(request, 'mes/client_list.html', {'clients': clients})


@login_required
def client_create(request):
    if request.method == 'POST':
        form = ClientForm(request.POST)
        if form.is_valid():
            client = form.save(commit=False)
            client.owner = request.user
            client.save()
            cache.delete(f'clients_{request.user.id}')
            cache.delete(f'home_stats_{request.user.id}')
            messages.success(request, 'Клиент успешно создан')
            return redirect('client_list')
    else:
        form = ClientForm()
    return render(request, 'mes/client_form.html', {'form': form})


@login_required
@owner_or_manager_required(Client)
def client_edit(request, pk):
    client = get_object_or_404(Client, pk=pk)

    if request.user.groups.filter(name='Managers').exists() and client.owner != request.user:
        messages.error(request, 'Менеджеры не могут редактировать чужих клиентов')
        return redirect('client_list')

    if request.method == 'POST':
        form = ClientForm(request.POST, instance=client)
        if form.is_valid():
            form.save()
            cache.delete(f'clients_{request.user.id}')
            cache.delete(f'home_stats_{request.user.id}')
            messages.success(request, 'Клиент успешно обновлен')
            return redirect('client_list')
    else:
        form = ClientForm(instance=client)
    return render(request, 'mes/client_form.html', {'form': form})


@login_required
@owner_or_manager_required(Client)
def client_delete(request, pk):
    client = get_object_or_404(Client, pk=pk)

    if request.user.groups.filter(name='Managers').exists() and client.owner != request.user:
        messages.error(request, 'Менеджеры не могут удалять чужих клиентов')
        return redirect('client_list')

    if request.method == 'POST':
        client.delete()
        cache.delete(f'clients_{request.user.id}')
        cache.delete(f'home_stats_{request.user.id}')
        messages.success(request, 'Клиент успешно удален')
        return redirect('client_list')
    return render(request, 'mes/client_confirm_delete.html', {'client': client})


@login_required
def message_list(request):
    cache_key = f'messages_{request.user.id}'
    messages_list = cache.get(cache_key)

    if not messages_list:
        if request.user.groups.filter(name='Managers').exists():
            messages_list = Message.objects.all()
        else:
            messages_list = Message.objects.filter(owner=request.user)
        cache.set(cache_key, messages_list, 60 * 2)

    return render(request, 'mes/message_list.html', {'messages': messages_list})


@login_required
def message_create(request):
    if request.method == 'POST':
        form = MessageForm(request.POST)
        if form.is_valid():
            message = form.save(commit=False)
            message.owner = request.user
            message.save()
            cache.delete(f'messages_{request.user.id}')
            messages.success(request, 'Сообщение успешно создано')
            return redirect('message_list')
    else:
        form = MessageForm()
    return render(request, 'mes/message_form.html', {'form': form})


@login_required
@owner_or_manager_required(Message)
def message_edit(request, pk):
    message = get_object_or_404(Message, pk=pk)

    if request.user.groups.filter(name='Managers').exists() and message.owner != request.user:
        messages.error(request, 'Менеджеры не могут редактировать чужие сообщения')
        return redirect('message_list')

    if request.method == 'POST':
        form = MessageForm(request.POST, instance=message)
        if form.is_valid():
            form.save()
            cache.delete(f'messages_{request.user.id}')
            messages.success(request, 'Сообщение успешно обновлено')
            return redirect('message_list')
    else:
        form = MessageForm(instance=message)
    return render(request, 'mes/message_form.html', {'form': form})


@login_required
@owner_or_manager_required(Message)
def message_delete(request, pk):
    message = get_object_or_404(Message, pk=pk)

    if request.user.groups.filter(name='Managers').exists() and message.owner != request.user:
        messages.error(request, 'Менеджеры не могут удалять чужие сообщения')
        return redirect('message_list')

    if request.method == 'POST':
        message.delete()
        cache.delete(f'messages_{request.user.id}')
        messages.success(request, 'Сообщение успешно удалено')
        return redirect('message_list')
    return render(request, 'mes/message_confirm_delete.html', {'message': message})


@login_required
def mailing_list(request):
    cache_key = f'mailings_{request.user.id}'
    mailings = cache.get(cache_key)

    if not mailings:
        if request.user.groups.filter(name='Managers').exists():
            mailings = Mailing.objects.all()
        else:
            mailings = Mailing.objects.filter(owner=request.user)
        cache.set(cache_key, mailings, 60 * 2)

    return render(request, 'mes/mailing_list.html', {'mailings': mailings})


@login_required
def mailing_create(request):
    if request.method == 'POST':
        form = MailingForm(request.POST, user=request.user)
        if form.is_valid():
            mailing = form.save(commit=False)
            mailing.owner = request.user
            mailing.save()
            form.save_m2m()
            cache.delete(f'mailings_{request.user.id}')
            cache.delete(f'home_stats_{request.user.id}')
            messages.success(request, 'Рассылка успешно создана')
            return redirect('mailing_list')
    else:
        form = MailingForm(user=request.user)
    return render(request, 'mes/mailing_form.html', {'form': form})


@login_required
@owner_or_manager_required(Mailing)
def mailing_edit(request, pk):
    mailing = get_object_or_404(Mailing, pk=pk)

    if request.user.groups.filter(name='Managers').exists() and mailing.owner != request.user:
        messages.error(request, 'Менеджеры не могут редактировать чужие рассылки')
        return redirect('mailing_list')

    if request.method == 'POST':
        form = MailingForm(request.POST, instance=mailing, user=request.user)
        if form.is_valid():
            form.save()

            cache.delete(f'mailings_{request.user.id}')
            cache.delete(f'home_stats_{request.user.id}')
            messages.success(request, 'Рассылка успешно обновлена')
            return redirect('mailing_list')
    else:
        form = MailingForm(instance=mailing, user=request.user)
    return render(request, 'mes/mailing_form.html', {'form': form})


@login_required
@owner_or_manager_required(Mailing)
def mailing_delete(request, pk):
    mailing = get_object_or_404(Mailing, pk=pk)

    if request.user.groups.filter(name='Managers').exists() and mailing.owner != request.user:
        messages.error(request, 'Менеджеры не могут удалять чужие рассылки')
        return redirect('mailing_list')

    if request.method == 'POST':
        mailing.delete()
        cache.delete(f'mailings_{request.user.id}')
        cache.delete(f'home_stats_{request.user.id}')
        messages.success(request, 'Рассылка успешно удалена')
        return redirect('mailing_list')
    return render(request, 'mes/mailing_confirm_delete.html', {'mailing': mailing})


@login_required
@owner_or_manager_required(Mailing)
def send_mailing_manual(request, pk):
    mailing = get_object_or_404(Mailing, pk=pk)

    if request.user.groups.filter(name='Managers').exists() and request.method == 'POST' and 'disable' in request.POST:
        mailing.status = 'disabled'
        mailing.save()
        cache.delete(f'mailings_{request.user.id}')
        cache.delete(f'home_stats_{request.user.id}')
        messages.success(request, 'Рассылка отключена')
        return redirect('mailing_list')

    if request.method == 'POST' and mailing.owner == request.user:
        success_count, error_count = send_mailing(mailing)
        cache.delete(f'home_stats_{request.user.id}')
        messages.success(
            request,
            f'Рассылка отправлена. Успешно: {success_count}, Ошибок: {error_count}'
        )
        return redirect('mailing_list')

    return render(request, 'mes/send_confirmation.html', {'mailing': mailing})


@login_required
def statistics(request):
    cache_key = f'statistics_{request.user.id}'
    stats = cache.get(cache_key)

    if not stats:
        if request.user.groups.filter(name='Managers').exists():
            total_mailings = Mailing.objects.count()
            active_mailings = Mailing.objects.filter(status='started').count()
            completed_mailings = Mailing.objects.filter(status='completed').count()
            disabled_mailings = Mailing.objects.filter(status='disabled').count()

            total_clients = Client.objects.count()
            total_messages = Message.objects.count()

            attempts = MailingAttempt.objects.all()
            total_attempts = attempts.count()
            successful_attempts = attempts.filter(status='success').count()
            failed_attempts = attempts.filter(status='failed').count()

            total_users = User.objects.filter(is_active=True).count()
            blocked_users = User.objects.filter(is_active=False).count()

            top_mailings = Mailing.objects.annotate(
                attempt_count=Count('mailingattempt')
            ).order_by('-attempt_count')[:5]

        else:
            user_mailings = Mailing.objects.filter(owner=request.user)
            total_mailings = user_mailings.count()
            active_mailings = user_mailings.filter(status='started').count()
            completed_mailings = user_mailings.filter(status='completed').count()
            disabled_mailings = user_mailings.filter(status='disabled').count()

            total_clients = Client.objects.filter(owner=request.user).count()
            total_messages = Message.objects.filter(owner=request.user).count()

            attempts = MailingAttempt.objects.filter(mailing__in=user_mailings)
            total_attempts = attempts.count()
            successful_attempts = attempts.filter(status='success').count()
            failed_attempts = attempts.filter(status='failed').count()

            total_users = None
            blocked_users = None

            top_mailings = user_mailings.annotate(
                attempt_count=Count('mailingattempt')
            ).order_by('-attempt_count')[:5]

        stats = {
            'total_mailings': total_mailings,
            'active_mailings': active_mailings,
            'completed_mailings': completed_mailings,
            'disabled_mailings': disabled_mailings,
            'total_clients': total_clients,
            'total_messages': total_messages,
            'total_attempts': total_attempts,
            'successful_attempts': successful_attempts,
            'failed_attempts': failed_attempts,
            'total_users': total_users,
            'blocked_users': blocked_users,
            'top_mailings': top_mailings,
        }
        cache.set(cache_key, stats, 60 * 5)

    return render(request, 'mes/statistics.html', stats)


@login_required
def mailing_attempts_list(request):
    if request.user.groups.filter(name='Managers').exists():
        attempts = MailingAttempt.objects.all().order_by('-attempt_time')
    else:
        user_mailings = Mailing.objects.filter(owner=request.user)
        attempts = MailingAttempt.objects.filter(mailing__in=user_mailings).order_by('-attempt_time')

    return render(request, 'mes/mailing_attempts_list.html', {'attempts': attempts})


class ClientDetailView(LoginRequiredMixin, DetailView):
    model = Client
    template_name = 'mes/client_detail.html'
    context_object_name = 'client'

    def get_queryset(self):
        if self.request.user.groups.filter(name='Managers').exists():
            return Client.objects.all()
        return Client.objects.filter(owner=self.request.user)


class MessageDetailView(LoginRequiredMixin, DetailView):
    model = Message
    template_name = 'mes/message_detail.html'
    context_object_name = 'message'

    def get_queryset(self):
        if self.request.user.groups.filter(name='Managers').exists():
            return Message.objects.all()
        return Message.objects.filter(owner=self.request.user)


class MailingDetailView(LoginRequiredMixin, DetailView):
    model = Mailing
    template_name = 'mes/mailing_detail.html'
    context_object_name = 'mailing'

    def get_queryset(self):
        if self.request.user.groups.filter(name='Managers').exists():
            return Mailing.objects.all()
        return Mailing.objects.filter(owner=self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['attempts'] = MailingAttempt.objects.filter(mailing=self.object).order_by('-attempt_time')
        return context
