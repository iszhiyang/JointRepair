(define
  (problem blocks-grounding-0008)
  (:domain BLOCKS)
  (:objects B D C A)
  (:INIT (CLEAR A) (CLEAR C) (CLEAR D) (ONTABLE A) (ONTABLE B) (ONTABLE D) (ON C B) (HANDEMPTY))
  (:goal (and (ON A B) (ON B C) (ON C D) (clear c))))
