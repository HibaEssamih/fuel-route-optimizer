from django.urls import path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from routes import views as v

urlpatterns = [
    path("", v.home),
    path("routes/<uuid:pk>/map/", v.home),
    path("api/v1/routes/optimize/", v.Optimize.as_view()),
    path("api/v1/routes/<uuid:pk>/", v.Detail.as_view()),
    path("api/v1/routes/<uuid:pk>/geojson/", v.Geo.as_view()),
    path("api/v1/health/", v.health),
    path("api/v1/ready/", v.health, {"ready": True}),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema")),
]
