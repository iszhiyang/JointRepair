(define
  (problem blocks-joint-0005)
  (:domain BLOCKS)
  (:objects E F B D C A)
  (:INIT (CLEAR A) (ONTABLE C) (ON A D) (ON D B) (ON B F) (ON F E) (ON E C) (HANDEMPTY))
  (:goal (and (ON E F) (ON F A) (ON A B) (ON B C) (ON C D) (on e c))))
