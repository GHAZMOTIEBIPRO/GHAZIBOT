from omega420 import infer_category,diverse_pairs,saving

assert infer_category("عطر رجالي","منوع")=="عطور"
assert infer_category("Baby stroller","منوع")=="أطفال"
assert infer_category("غسالة ملابس","منوع")=="أجهزة منزلية"
assert infer_category("منتج مجهول","منوع")=="منوع"
assert infer_category("عطر وشامبو","منوع")=="منوع"
assert infer_category("عطر","ملابس")=="ملابس"

rows=[
 {"sourceKey":"a","id":1},
 {"sourceKey":"a","id":2},
 {"sourceKey":"b","id":3}
]

pairs=list(diverse_pairs(rows))

assert len(pairs)==2

assert all(
 a["sourceKey"]!=b["sourceKey"]
 for a,b in pairs
)

assert saving({"highest":100,"lowest":50})==0.5

print("OMEGA420 TESTS PASSED")
