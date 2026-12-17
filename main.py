from kivy.app import App
from kivy.lang import Builder
from kivy.properties import ObjectProperty, StringProperty, NumericProperty
from kivy.uix.screenmanager import ScreenManager, Screen
from kivy.uix.popup import Popup
from kivy.uix.label import Label
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.utils import platform
from database import Database
import os

class LoginScreen(Screen): pass
class HomeScreen(Screen): pass
class ShopScreen(Screen): pass
class DataScreen(Screen): pass

class MahsoobApp(App):
    current_user=None
    current_shop=None
    status_text=StringProperty('جاهز للعمل دون إنترنت')
    def build(self):
        self.title='محسوب'
        self.db=Database()
        return Builder.load_file(os.path.join(os.path.dirname(__file__),'app.kv'))
    def login(self, username, pin):
        user=self.db.authenticate(username,pin)
        if not user:
            self.msg('بيانات الدخول غير صحيحة'); return
        self.current_user=user
        self.root.current='home'
        self.refresh_shops()
    def msg(self, text): Popup(title='محسوب',content=Label(text=text),size_hint=(.85,.3)).open()
    def refresh_shops(self):
        rows=self.db.list_rows('shops',None)
        box=self.root.get_screen('home').ids.shop_list
        box.clear_widgets()
        for row in rows:
            b=Button(text=row['name'],size_hint_y=None,height='48dp',on_release=lambda x,sid=row['id']:self.open_shop(sid))
            box.add_widget(b)
        if not rows: box.add_widget(Label(text='مافي محلات. أضف أول محل.',size_hint_y=None,height='40dp'))
    def open_shop(self,sid):
        self.current_shop=sid; self.root.current='shop'; self.refresh_shop_data()
    def add_shop_dialog(self):
        self.form('إضافة محل',[('اسم المحل','name'),('العنوان','address'),('أرقام الهاتف (افصل بينها بفاصلة)','phones'),('رسالة الفاتورة (اختياري)','note')],self.save_shop)
    def save_shop(self,d):
        if not d['name'].strip(): self.msg('اكتب اسم المحل'); return
        self.db.create_shop(d['name'],d['address'],d['phones'],d['note'],self.current_user['id']); self.refresh_shops()
    def refresh_shop_data(self):
        s=self.root.get_screen('shop'); sid=self.current_shop
        s.ids.shop_title.text=next((x['name'] for x in self.db.list_rows('shops',None) if x['id']==sid),'المحل')
        s.ids.shop_summary.text=f"الأصناف: {len(self.db.list_rows('items',sid))}   |   العملاء والموردون: {len(self.db.list_rows('parties',sid))}   |   المصروفات: {len(self.db.list_rows('expenses',sid))}"
    def form(self,title,fields,callback):
        outer=BoxLayout(orientation='vertical',spacing=8,padding=10)
        inputs={}
        for hint,key in fields:
            ti=TextInput(hint_text=hint,multiline=False,size_hint_y=None,height='42dp')
            inputs[key]=ti; outer.add_widget(ti)
        actions=BoxLayout(size_hint_y=None,height='44dp')
        pop=Popup(title=title,content=outer,size_hint=(.92,.8),auto_dismiss=False)
        save=Button(text='حفظ'); cancel=Button(text='إلغاء')
        def go(*a):
            callback({k:v.text for k,v in inputs.items()}); pop.dismiss(); self.refresh_shop_data()
        save.bind(on_release=go); cancel.bind(on_release=pop.dismiss)
        actions.add_widget(save); actions.add_widget(cancel); outer.add_widget(actions); pop.open()
    def add_customer(self):
        self.form('إضافة عميل',[('اسم العميل','name'),('الهاتف','phone'),('العنوان','address'),('الرصيد الافتتاحي','opening'),('عملة الرصيد (مثلاً SDG)','currency')],lambda d:self._add_party('customer',d))
    def add_supplier(self):
        self.form('إضافة مورد',[('اسم المورد','name'),('الهاتف','phone'),('العنوان','address'),('الرصيد الافتتاحي','opening'),('عملة الرصيد (مثلاً SDG)','currency')],lambda d:self._add_party('supplier',d))
    def _add_party(self,kind,d):
        if d['name'].strip(): self.db.add_party(self.current_shop,kind,d['name'],d['phone'],d['address'],d['opening'] or 0,d['currency'] or 'SDG',self.current_user['id'])
    def add_item(self):
        self.form('إضافة صنف',[('اسم الصنف','name'),('الكمية','qty'),('تكلفة الوحدة','cost'),('عملة التكلفة','cost_currency'),('سعر البيع','price'),('عملة البيع','sale_currency')],self._save_item)
    def _save_item(self,d):
        if d['name'].strip(): self.db.add_item(self.current_shop,d['name'],d['qty'] or 0,d['cost'] or 0,d['cost_currency'] or 'SDG',d['price'] or 0,d['sale_currency'] or 'SDG',self.current_user['id'])
    def add_expense(self):
        self.form('تسجيل مصروف',[('بيان المصروف','title'),('المبلغ','amount'),('العملة','currency')],self._save_expense)
    def _save_expense(self,d):
        if d['title'].strip() and d['amount'].strip(): self.db.add_expense(self.current_shop,d['title'],d['amount'],d['currency'] or 'SDG',self.current_user['id'])
    def show_data(self,table,title):
        rows=self.db.list_rows(table,self.current_shop)
        text='\n'.join(' | '.join(str(v) for v in row.values()) for row in rows) or 'لا توجد بيانات بعد'
        self.msg(title+'\n\n'+text[:2500])
    def backup(self):
        path=os.path.join(os.path.dirname(__file__),'mahsoob-backup.json')
        self.db.backup_json(path); self.msg('تم إنشاء نسخة احتياطية محلية في مجلد التطبيق:\n'+path)
    def logout(self): self.current_user=None; self.current_shop=None; self.root.current='login'

if __name__=='__main__': MahsoobApp().run()
