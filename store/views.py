from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, authenticate, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q, Avg
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from .models import *
from .forms import RegisterForm, UserEditForm, ProfileEditForm, ProductForm, ReviewForm
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import datetime, timezone
from .models import Category
from .models import Favorite

def home(request):
    discounted_products = Product.objects.filter(discount__gt=0).annotate(avg_rating=Avg('reviews__rating'))[:4]
    recommended = Product.objects.all().order_by('-created_at').annotate(avg_rating=Avg('reviews__rating'))[:4]
    favorites_ids = []
    if request.user.is_authenticated:
        favorites_ids = request.user.favorites.values_list('product_id', flat=True)
    context = {
        'discounted_products': discounted_products,
        'recommended': recommended,
        'favorites_ids': favorites_ids,
    }
    return render(request, 'store/home.html', context)

def product_list(request):
    products = Product.objects.all().annotate(avg_rating=Avg('reviews__rating'))
    products = Product.objects.annotate(avg_rating=Avg('reviews__rating')).all()
    query = request.GET.get('q')
    if query:
        products = products.filter(Q(name__icontains=query) | Q(description__icontains=query))
    return render(request, 'store/product_list.html', {'products': products})

def product_detail(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    size_list = product.sizes.split(',') if product.has_sizes and product.sizes else []
    reviews = product.reviews.all().order_by('-created_at')
    avg_rating = reviews.aggregate(models.Avg('rating'))['rating__avg'] or 0
    review_form = ReviewForm()
    
    if request.method == 'POST' and request.user.is_authenticated:
        form = ReviewForm(request.POST, request.FILES)
        if form.is_valid():
            review = form.save(commit=False)
            review.product = product
            review.user = request.user
            review.save()
            messages.success(request, 'Спасибо за отзыв!')
            return redirect('product_detail', product_id=product.id)
    
    context = {
        'product': product,
        'size_list': size_list,
        'reviews': reviews,
        'avg_rating': avg_rating,
        'review_form': review_form,
    }
    return render(request, 'store/product_detail.html', context)

@login_required
def product_detail(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    size_list = product.sizes.split(',') if product.has_sizes and product.sizes else []
    
    # Обработка отзыва
    if request.method == 'POST' and 'submit_review' in request.POST:
        form = ReviewForm(request.POST, request.FILES)
        if form.is_valid():
            review = form.save(commit=False)
            review.product = product
            review.user = request.user
            review.save()
            messages.success(request, 'Спасибо за отзыв!')
            return redirect('product_detail', product_id=product.id)
    else:
        form = ReviewForm()
    
    # Получить все отзывы и средний рейтинг
    reviews = product.reviews.all().order_by('-created_at')
    avg_rating = reviews.aggregate(Avg('rating'))['rating__avg'] or 0
    
    context = {
        'product': product,
        'size_list': size_list,
        'reviews': reviews,
        'avg_rating': round(avg_rating, 1),
        'form': form,
    }
    return render(request, 'store/product_detail.html', context)


@login_required
def add_to_cart(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    cart, _ = Cart.objects.get_or_create(user=request.user)
    size = request.POST.get('size', '')
    quantity = int(request.POST.get('quantity', 1))

    if product.has_sizes and not size:
        messages.error(request, 'Пожалуйста, выберите размер.')
        return redirect('product_detail', product_id=product.id)

    cart_item, created = CartItem.objects.get_or_create(
        cart=cart, product=product, size=size,
        defaults={'quantity': quantity}
    )
    if not created:
        cart_item.quantity += quantity
        cart_item.save()
    messages.success(request, 'Товар добавлен в корзину.')
    return redirect('cart')

@login_required
def cart_view(request):
    cart, _ = Cart.objects.get_or_create(user=request.user)
    return render(request, 'store/cart.html', {'cart': cart})

@login_required
def update_cart(request, item_id):
    item = get_object_or_404(CartItem, id=item_id, cart__user=request.user)
    quantity = int(request.POST.get('quantity', 0))
    if quantity > 0:
        item.quantity = quantity
        item.save()
    else:
        item.delete()
    return redirect('cart')

@login_required
def remove_from_cart(request, item_id):
    item = get_object_or_404(CartItem, id=item_id, cart__user=request.user)
    item.delete()
    return redirect('cart')

@login_required
def checkout(request):
    cart, _ = Cart.objects.get_or_create(user=request.user)
    if not cart.items.exists():
        messages.error(request, 'Корзина пуста.')
        return redirect('cart')

    if request.method == 'POST':
        payment_method = request.POST.get('payment_method')
        address = request.POST.get('address')
        phone = request.POST.get('phone')
        if not address or not phone:
            messages.error(request, 'Заполните все поля.')
            return render(request, 'store/checkout.html', {'cart': cart})

        order = Order.objects.create(
            user=request.user,
            total_price=cart.total_price,
            payment_method=payment_method,
            address=address,
            phone=phone
        )
        for item in cart.items.all():
            OrderItem.objects.create(
                order=order,
                product=item.product,
                quantity=item.quantity,
                size=item.size,
                price=item.product.final_price
            )
        cart.items.all().delete()  # очищаем корзину
        messages.success(request, 'Заказ оформлен! Спасибо за покупку.')
        return redirect('home')
    return render(request, 'store/checkout.html', {'cart': cart})

def register_view(request):
    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, 'Регистрация успешна!')
            return redirect('home')
    else:
        form = RegisterForm()
    return render(request, 'store/register.html', {'form': form})

def login_view(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)
        if user:
            login(request, user)
            return redirect('home')
        messages.error(request, 'Неверное имя пользователя или пароль.')
    return render(request, 'store/login.html')

def logout_view(request):
    logout(request)
    return redirect('home')

@login_required
def profile_view(request):
    return render(request, 'store/profile.html')

@login_required
def edit_profile_view(request):
    if request.method == 'POST':
        user_form = UserEditForm(request.POST, instance=request.user)
        profile_form = ProfileEditForm(request.POST, request.FILES, instance=request.user.profile)
        if user_form.is_valid() and profile_form.is_valid():
            user_form.save()
            profile_form.save()
            messages.success(request, 'Профиль обновлён.')
            return redirect('profile')
    else:
        user_form = UserEditForm(instance=request.user)
        profile_form = ProfileEditForm(instance=request.user.profile)
    return render(request, 'store/edit_profile.html', {'user_form': user_form, 'profile_form': profile_form})

@login_required
def become_seller(request):
    if request.method == 'POST':
        message = request.POST.get('message', '')
        SellerRequest.objects.create(user=request.user, message=message)
        messages.success(request, 'Заявка отправлена администратору.')
        return redirect('profile')
    return render(request, 'store/become_seller.html')

@login_required
def seller_dashboard(request):
    if not request.user.profile.is_seller:
        messages.error(request, 'Вы не являетесь продавцом.')
        return redirect('home')
    products = Product.objects.filter(seller=request.user)
    return render(request, 'store/seller_dashboard.html', {'products': products})

@login_required
def add_product(request):
    if not request.user.profile.is_seller:
        messages.error(request, 'Доступ запрещён.')
        return redirect('home')
    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES)
        if form.is_valid():
            product = form.save(commit=False)
            product.seller = request.user
            product.save()
            messages.success(request, 'Товар добавлен.')
            return redirect('seller_dashboard')
    else:
        form = ProductForm()
    return render(request, 'store/add_product.html', {'form': form})

@login_required
def edit_product(request, product_id):
    product = get_object_or_404(Product, id=product_id, seller=request.user)
    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES, instance=product)
        if form.is_valid():
            form.save()
            messages.success(request, 'Товар обновлён.')
            return redirect('seller_dashboard')
    else:
        form = ProductForm(instance=product)
    return render(request, 'store/edit_product.html', {'form': form, 'product': product})

@login_required
@require_POST
def add_review(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    form = ReviewForm(request.POST, request.FILES)  # важно: request.FILES
    if form.is_valid():
        review = form.save(commit=False)
        review.product = product
        review.user = request.user
        review.save()
        messages.success(request, 'Спасибо за отзыв!')
    else:
        messages.error(request, f'Ошибка: {form.errors}')
    return redirect('product_detail', product_id=product.id)

def custom_404(request, exception):
    return render(request, '404.html', status=404)

def seller_profile(request, user_id):
    seller = get_object_or_404(User, id=user_id, profile__is_seller=True)
    products = Product.objects.filter(seller=seller)
    discounted_products = products.filter(discount__gt=0)
    # средний рейтинг всех товаров продавца (через отзывы на товары)
    avg_rating = products.aggregate(avg_rating=Avg('reviews__rating'))['avg_rating'] or 0
    # стаж на сайте (дни, недели, годы)
    now = timezone.now()
    joined = seller.date_joined
    delta = now - joined
    days = delta.days
    if days < 7:
        experience = f"{days} дней"
    elif days < 365:
        weeks = days // 7
        experience = f"{weeks} недель"
    else:
        years = days // 365
        experience = f"{years} год" if years == 1 else f"{years} лет"
    
    context = {
        'seller': seller,
        'products': products,
        'discounted_products': discounted_products,
        'avg_rating': round(avg_rating, 1),
        'experience': experience,
    }
    return render(request, 'store/seller_profile.html', context)

def category_list(request):
    categories = Category.objects.all()
    return render(request, 'store/category_list.html', {'categories': categories})

def category_products(request, slug):
    category = get_object_or_404(Category, slug=slug)
    products = Product.objects.filter(category=category)
    return render(request, 'store/category_products.html', {'category': category, 'products': products})

@login_required
def toggle_favorite(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    favorite, created = Favorite.objects.get_or_create(user=request.user, product=product)
    if not created:
        favorite.delete()
        is_favorite = False
    else:
        is_favorite = True
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'is_favorite': is_favorite})
    return redirect('product_detail', product_id=product.id)

@login_required
def favorites_list(request):
    favorites = Favorite.objects.filter(user=request.user).select_related('product')
    return render(request, 'store/favorites.html', {'favorites': favorites})

def category_products(request, slug):
    category = get_object_or_404(Category, slug=slug)
    products = Product.objects.filter(category=category).annotate(avg_rating=Avg('reviews__rating'))
    
def seller_profile(request, user_id):
    seller = get_object_or_404(User, id=user_id, profile__is_seller=True)
    products = Product.objects.filter(seller=seller).annotate(avg_rating=Avg('reviews__rating'))
    discounted_products = products.filter(discount__gt=0)
    
def product_list(request):
    products = Product.objects.all().annotate(avg_rating=Avg('reviews__rating'))
    # ... сортировка
    if request.user.is_authenticated:
        user_favorites = set(Favorite.objects.filter(user=request.user).values_list('product_id', flat=True))
    else:
        user_favorites = set()
    return render(request, 'store/product_list.html', {'products': products, 'user_favorites': user_favorites})

def category_products(request, slug):
    category = get_object_or_404(Category, slug=slug)
    products = Product.objects.filter(category=category).annotate(avg_rating=Avg('reviews__rating'))
    
def product_list(request):
    products = Product.objects.all()
    query = request.GET.get('q')
    if query:
        products = products.filter(Q(name__icontains=query) | Q(description__icontains=query))
    context = {'products': products}
    if request.user.is_authenticated:
        user_favorites = set(Favorite.objects.filter(user=request.user).values_list('product_id', flat=True))
        context['user_favorites'] = user_favorites
    return render(request, 'store/product_list.html', context)