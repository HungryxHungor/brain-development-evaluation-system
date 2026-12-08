from django.contrib.auth import logout
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect
from django.urls import reverse, reverse_lazy
from django.views.generic import FormView, RedirectView, TemplateView

from .forms import ApprovedAuthenticationForm, RegistrationForm
from .permissions import TeacherRequiredMixin
from .services import get_dashboard_url_name
from .forms import ProfileForm
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import UpdateView

class HomeRedirectView(RedirectView):
    permanent = False

    def get_redirect_url(self, *args, **kwargs):
        user = self.request.user
        if user.is_authenticated and user.is_approved:
            return reverse(get_dashboard_url_name(user))
        return reverse("accounts:login")


class AccountLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = ApprovedAuthenticationForm

    def dispatch(self, request, *args, **kwargs):
        user = request.user
        if user.is_authenticated:
            if user.is_approved:
                return redirect(get_dashboard_url_name(user))
            logout(request)  # approval revoked mid-session: avoid a redirect loop
        return super().dispatch(request, *args, **kwargs)

    def get_default_redirect_url(self):
        return reverse(get_dashboard_url_name(self.request.user))


class RegisterView(FormView):
    template_name = "accounts/register.html"
    form_class = RegistrationForm
    success_url = reverse_lazy("accounts:pending")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("accounts:home")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        form.save()
        return super().form_valid(form)


class PendingApprovalView(TemplateView):
    template_name = "accounts/pending.html"


# Placeholder dashboard

class TeacherDashboardView(TeacherRequiredMixin, TemplateView):
    template_name = "accounts/placeholder_dashboard.html"
    extra_context = {"dashboard_title": "Teacher dashboard"}


class ProfileEditView(LoginRequiredMixin, UpdateView):
    form_class = ProfileForm
    template_name = "accounts/profile_edit.html"
    success_url = reverse_lazy("accounts:profile")

    def get_object(self, queryset=None):
        return self.request.user  # users can only ever edit themselves

    def form_valid(self, form):
        messages.success(self.request, "Profile updated.")
        return super().form_valid(form)