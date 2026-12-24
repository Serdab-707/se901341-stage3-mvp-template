import services as s
c = s.connect('tours.db')
if not s.one(c, 'SELECT 1 FROM Users'):
    s.register(c,'مدير','admin@tours.jo','0790000000','Admin123','Admin')
    s.register(c,'سائح','user@tours.jo','0791111111','User123')
    a = s.login(c,'admin@tours.jo','Admin123')
    for t in [('رحلة البتراء','البتراء','انطلاق 7ص، جولة، غداء، عودة 7م','2027-01-15',25,20),('مغامرة وادي رم','وادي رم','جيب وتخييم','2027-01-22',40,5)]:
        s.save_tour(c,a,*t)
    print('done')
