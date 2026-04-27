from django.contrib import admin
from .models import Category, Product, Profile, SellerRequest, Order, Review

admin.site.register(Category)
admin.site.register(Product)
admin.site.register(Profile)
admin.site.register(SellerRequest)
admin.site.register(Order)
admin.site.register(Review)