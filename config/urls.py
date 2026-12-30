from django.contrib import admin
from django.urls import include, path

from linkedtrust_auth.views import RedirectView

from dashboard import (activity, amplify, asks, auth, boardclaims, cases, certificates, deletions, events,
                      layouts, members, mydata, mydownload, nav, newcomer, news, notifications, onboarding, tasks, team, views)
from ghost import views as ghost_views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("auth/login/", auth.login_page, name="login"),
    path("auth/linkedtrust/redirect", RedirectView.as_view(), name="linkedtrust_start"),
    path("auth/linkedtrust/callback", auth.Callback.as_view(), name="linkedtrust_callback"),
    path("api/", include(auth.urls)),
    path("api/", include(layouts.urls)),
    path("api/", include(nav.urls)),
    path("api/", include(notifications.urls)),
    path("api/", include(onboarding.urls)),
    path("api/", include(certificates.urls)),
    path("api/", include(tasks.urls)),
    path("api/", include(boardclaims.urls)),
    path("api/", include(amplify.urls)),
    path("api/", include(events.urls)),
    path("api/", include(asks.urls)),
    path("api/", include(cases.urls)),
    path("api/", include(team.urls)),
    path("api/", include(members.urls)),
    path("api/", include(activity.urls)),
    path("api/", include(news.urls)),
    path("api/", include(ghost_views.urls)),
    path("", views.home, name="home"),
    path("robots.txt", views.robots, name="robots"),
    path("onboarding/", views.onboarding_page, name="onboarding"),
    path("d/<slug:dashboard>/", views.dashboard, name="dashboard"),
    path("amplify/<int:pk>/", views.amplify_post, name="amplify-post"),
    path("certificates/requests/", views.certificate_requests_page, name="certificate-requests"),
    path("tasks/completions/", views.completions_page, name="task-completions"),
    path("tasks/completions/<int:pk>/delete/", views.completion_delete, name="task-completion-delete"),
    path("tasks/<int:pk>/", views.task_page, name="task-page"),
    path("people/", views.people_page, name="people"),
    path("people/progress/", views.progress_page, name="people-progress"),
    path("people/deletions/", deletions.deletions_page, name="deletions"),
    path("me/cards/", newcomer.show_all, name="show-all-cards"),
    path("me/data/", mydata.data_page, name="my-data"),
    path("me/data/download/", mydownload.download, name="my-data-download"),
]

handler404 = "dashboard.errors.not_found"
handler500 = "dashboard.errors.server_error"
