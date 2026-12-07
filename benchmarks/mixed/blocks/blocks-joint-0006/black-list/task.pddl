(define
  (problem blocks-joint-0006)
  (:domain BLOCKS)
  (:objects D B A C)
  (:INIT (CLEAR C) (CLEAR A) (CLEAR B) (CLEAR D) (ONTABLE C) (ONTABLE A) (ONTABLE B) (ONTABLE D) (HANDEMPTY))
  (:goal (and (ON D C) (ON C B) (ON B A) (on c a))))
