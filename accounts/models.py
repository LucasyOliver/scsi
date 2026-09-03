'''
Custom user model with email-based authentication for SCSI.
Fulfills ADR-003, RF-01, and PRD Section 18.1.
'''

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone


class CustomUserManager(BaseUserManager):
    '''
    Manager for CustomUser where email is the unique identifier for authentication.
    '''

    def create_user(self, email, password=None, **extra_fields):
        '''
        Create and save a regular user with the given email and password.
        '''
        if not email:
            raise ValueError('O endereço de e-mail é obrigatório.')

        email = self.normalize_email(email)
        extra_fields.setdefault('is_active', True)
        extra_fields.setdefault('is_staff', False)
        extra_fields.setdefault('is_superuser', False)

        user = self.model(email=email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()

        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        '''
        Create and save a superuser with the given email and password.
        '''
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)

        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superusuário precisa ter is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superusuário precisa ter is_superuser=True.')

        return self.create_user(email, password, **extra_fields)


class CustomUser(AbstractBaseUser, PermissionsMixin):
    '''
    Custom user model where email is the primary login credential.
    User is globally identified and decoupled from specific brokerages.
    Brokerage affiliation is established exclusively via TenantMembership.
    '''

    email = models.EmailField(
        unique=True,
        db_index=True,
        verbose_name='E-mail',
        help_text='Endereço de e-mail corporativo único no sistema'
    )
    first_name = models.CharField(
        max_length=150,
        blank=True,
        verbose_name='Nome'
    )
    last_name = models.CharField(
        max_length=150,
        blank=True,
        verbose_name='Sobrenome'
    )
    phone = models.CharField(
        max_length=30,
        blank=True,
        verbose_name='Telefone / WhatsApp'
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name='Ativo',
        help_text='Indica se o usuário pode acessar a plataforma'
    )
    is_staff = models.BooleanField(
        default=False,
        verbose_name='Equipe técnica',
        help_text='Indica se o usuário pode acessar o Django Admin técnico'
    )
    date_joined = models.DateTimeField(
        default=timezone.now,
        verbose_name='Data de cadastro'
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name='Criado em'
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name='Atualizado em'
    )

    objects = CustomUserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    class Meta:
        verbose_name = 'Usuário'
        verbose_name_plural = 'Usuários'
        ordering = ['-date_joined']

    def __str__(self):
        full_name = self.get_full_name()
        if full_name:
            return f'{full_name} ({self.email})'
        return self.email

    def get_full_name(self):
        '''
        Return the first_name plus the last_name, with a space in between.
        '''
        full_name = f'{self.first_name} {self.last_name}'.strip()
        return full_name or self.email

    def get_short_name(self):
        '''
        Return the short name for the user.
        '''
        return self.first_name or self.email.split('@')[0]
