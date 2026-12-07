(define
  (problem blocks-joint-0007)
  (:domain BLOCKS)
  (:objects A D C E B)
  (:INIT (CLEAR B) (CLEAR E) (CLEAR C) (ONTABLE D) (ONTABLE E) (ONTABLE C) (ON B A) (ON A D) (HANDEMPTY) (on c a))
  (:goal (and (ON D C) (ON C B) (ON B A) (ON A E))))
