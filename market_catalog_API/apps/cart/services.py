from apps.cart.models import Cart

SESSION_KEY="guest_cart_id"

def get_cart(request):
    if request.user.is_authenticated:
        cart, created = Cart.objects.get_or_create(user=request.user)
        guest_id = request.session.pop(SESSION_KEY, None)
        if guest_id and guest_id != cart.id:
            from apps.cart.tasks import merge_guest_cart
            merge_guest_cart.delay(guest_id,cart.id)
        return cart

    cart= Cart.objects.filter(id=request.session.get(SESSION_KEY),user=None).first()
    if cart is None:
        if not request.session.session_key:
            request.session.save()
        cart=Cart.objects.create(session_key=request.session.session_key)
        request.session[SESSION_KEY]=cart.id
    else:
        cart.save(update_fields=["updated_at"]) 
    return cart

def is_owner(request, cart):
    if cart.user_id:
        return cart.user_id == request.user.id
    return cart.id == request.session.get(SESSION_KEY)