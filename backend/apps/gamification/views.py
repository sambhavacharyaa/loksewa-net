from django.http import JsonResponse
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from apps.community.services import get_user_total_points

from . import services
from .models import GamificationSettings, Level, RedemptionStatus, Reward, RewardRedemption


def rewards(request):
    settings_obj = GamificationSettings.get_solo()
    catalogue = list(Reward.objects.filter(active=True))

    balance = None
    level = None
    next_level = None
    level_progress_pct = None
    points_to_next_level = None
    my_redemptions = None
    pending_reward_ids = set()

    if request.user.is_authenticated:
        balance = get_user_total_points(request.user)
        level = services.get_level_for_points(balance)
        next_level = Level.objects.filter(min_points__gt=balance).order_by("min_points").first()
        if next_level:
            floor = level.min_points if level else 0
            span = next_level.min_points - floor
            level_progress_pct = max(0, min(100, round((balance - floor) / span * 100))) if span > 0 else 100
            points_to_next_level = next_level.min_points - balance
        my_redemptions = RewardRedemption.objects.filter(user=request.user).select_related("reward")[:20]
        pending_reward_ids = {r.reward_id for r in my_redemptions if r.status == RedemptionStatus.PENDING}

    tiles = []
    for reward in catalogue:
        is_sold_out = reward.stock is not None and reward.stock <= 0
        is_pending = reward.id in pending_reward_ids
        is_affordable = balance is not None and balance >= reward.points_cost
        tiles.append(
            {
                "obj": reward,
                "is_sold_out": is_sold_out,
                "is_low_stock": reward.stock is not None and 0 < reward.stock <= 5,
                "is_pending": is_pending,
                "is_affordable": is_affordable,
                "points_needed": max(0, reward.points_cost - balance) if balance is not None else reward.points_cost,
                "progress_pct": max(0, min(100, round((balance or 0) / reward.points_cost * 100))) if reward.points_cost else 100,
            }
        )

    show_coming_soon = settings_obj.show_coming_soon_reward_tile and len(catalogue) < 6

    return render(
        request,
        "gamification/rewards.html",
        {
            "tiles": tiles,
            "balance": balance,
            "level": level,
            "next_level": next_level,
            "level_progress_pct": level_progress_pct,
            "points_to_next_level": points_to_next_level,
            "my_redemptions": my_redemptions,
            "show_coming_soon": show_coming_soon,
            "settings_obj": settings_obj,
        },
    )


@login_required
@require_http_methods(["POST"])
def redeem(request, reward_id):
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    try:
        services.request_redemption(request.user, reward_id)
        if is_ajax:
            return JsonResponse({"ok": True, "balance": get_user_total_points(request.user)})
        messages.success(request, "Redemption request submitted — an admin will review it soon.")
    except Reward.DoesNotExist:
        if is_ajax:
            return JsonResponse({"ok": False, "error": "That reward isn't available anymore."}, status=404)
        messages.error(request, "That reward isn't available anymore.")
    except ValueError as exc:
        if is_ajax:
            return JsonResponse({"ok": False, "error": str(exc)}, status=400)
        messages.error(request, str(exc))
    return redirect("gamification:rewards")
