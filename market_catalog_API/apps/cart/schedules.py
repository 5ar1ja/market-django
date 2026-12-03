from celery.schedules import crontab

CART_BEAT_SCHEDULE={
    "cart-cleanup-abandoned-guest-carts":{
        "task":"apps.cart.tasks.cleanup_abandoned_guest_carts",
        "schedule":crontab(hour=3,minute=0),
    },
}
