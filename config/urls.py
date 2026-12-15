from django.contrib import admin
from django.contrib.auth import views as auth
from django.contrib.auth.decorators import login_required
from django.urls import path

from ratings import model_settings, views

urlpatterns = [
    path(
        "admin/ai-model/",
        admin.site.admin_view(model_settings.settings_view),
        name="model_settings",
    ),
    path("admin/", admin.site.urls),
    path(
        "login/",
        auth.LoginView.as_view(
            template_name="auth.html",
            redirect_authenticated_user=True,
            extra_context={"title": "登录食记", "submit": "登录"},
        ),
        name="login",
    ),
    path("guest/", views.guest, name="guest"),
    path("register/", views.register, name="register"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),
    path(
        "password/",
        auth.PasswordChangeView.as_view(
            template_name="auth.html",
            success_url="/me/",
            extra_context={"title": "修改密码", "submit": "保存密码"},
        ),
        name="password",
    ),
    path("", views.home, name="home"),
    path("ranking/", views.ranking, name="ranking"),
    path("insights/", views.insights, name="insights"),
    path("people/", views.people, name="people"),
    path("options/", views.options, name="options"),
    path(
        "restaurant/<int:pk>/", views.detail, {"kind": "restaurant"}, name="restaurant"
    ),
    path("dish/<int:pk>/", views.detail, {"kind": "dish"}, name="dish"),
    path("members/<int:pk>/", views.profile, name="member"),
    path("me/", login_required(views.profile), name="profile"),
    path("post/<int:pk>/delete/", views.delete_post, name="delete_post"),
    path("new/", views.edit, name="create"),
    path("edit/<int:pk>/", views.edit, name="edit"),
    path("delete/<int:pk>/", views.delete, name="delete"),
    path("photo/<int:pk>/<str:size>/", views.photo, name="photo"),
]
