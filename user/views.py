from django.shortcuts import render
from django.contrib.auth.forms import UserCreationForm
from django.shortcuts import redirect 
from django.contrib.auth import login,logout
from django.contrib.auth.decorators import login_required

# Create your views here.
def register(request):
  if request.method == 'POST':
    form = UserCreationForm(request.POST)
    if form.is_valid():
      user = form.save()
      login(request, user)
      return redirect('metro:passenger_dashboard')
  else:
    form = UserCreationForm()
  return render(request, 'user/register.html', {'form': form})

@login_required
def logout_view(request):
  logout(request)
  return redirect('login')